"""E5 (optional extension): cognitive supervisor with a local language model.

Runs on the host (Windows, Linux or macOS) next to the layered deployment started with
docker compose, and a local Ollama server with a small model (for example qwen2.5:3b).

For every trial a fault with a KNOWN root cause is injected in the running stack, the same
observation (container states, heartbeat silence and the last log lines) is given to:
  - the rule-based supervisor (rules R1 exited / R2 no heartbeat; it cannot name causes
    beyond those two), and
  - the cognitive supervisor (language model), which must name the root cause and propose
    one recovery action from a closed list.
The language model never touches the system: its proposal is validated against the
whitelist by a deterministic executor (neuro-symbolic safety pattern).

Writes results/E5/<tag>/trials.jsonl (one trial per line, including the observation given to
both supervisors). usage:
  python -m tb.e5_cognitive --model qwen2.5:3b --trials 20
  python -m tb.e5_cognitive --model llama3.1:8b --trials 20 --load
With --load, a sensor fleet (100 sensors at 1 Hz plus a fall event every 0.5 s) runs in the
loadgen container during the whole campaign, so the alert latency of the reactive agent can be
measured while faults are injected and the cognitive supervisor is working
(results/E5/<tag>/load.events.csv).
"""
import argparse
import json
import os
import random
import subprocess
import threading
import time
import urllib.request

import paho.mqtt.client as mqtt

COMPOSE = ["docker", "compose", "-f", os.path.join("deploy", "docker-compose.yml")]
FAULTS = {  # label -> (inject, recover, expected recovery action)
    "agent_crash": (["kill", "core-supervisor"], ["up", "-d", "core-supervisor"], "restart:core-supervisor"),
    "agent_hang": (["pause", "edge-supervisor"], ["unpause", "edge-supervisor"], "restart:edge-supervisor"),
    "db_down": (["stop", "db"], ["start", "db"], "restart:db"),
    "core_broker_down": (["stop", "core-broker"], ["start", "core-broker"], "restart:core-broker"),
    "edge_broker_down": (["stop", "edge-broker"], ["start", "edge-broker"], "restart:edge-broker"),
}
CAUSES = list(FAULTS)
ACTIONS = sorted({v[2] for v in FAULTS.values()} | {"alert:caregiver", "none"})
SERVICES = ["db", "core-broker", "edge-broker", "edge-supervisor", "core-supervisor"]
AGENTS = ["reactive", "ingest", "deliberative", "interface"]


def sh(args, timeout=60):
    return subprocess.run(COMPOSE + args, capture_output=True, text=True, timeout=timeout)


class Heartbeats:
    def __init__(self, port_core=None, port_edge=1884):
        self.last = {}
        self.clients = []
        for port in [p for p in (port_edge, port_core) if p]:
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"e5-hb-{port}-{time.time_ns()}")
            c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe("aal/sys/hb/#")
            c.on_message = self._on
            c.reconnect_delay_set(1, 2)
            c.connect_async("127.0.0.1", port, 5)
            c.loop_start()
            self.clients.append(c)

    def _on(self, client, userdata, msg):
        try:
            self.last[json.loads(msg.payload)["agent"]] = time.time()
        except Exception:
            pass

    def silence(self):
        now = time.time()
        return {a: round(now - self.last.get(a, 0), 1) if a in self.last else None for a in AGENTS}


def observe(hb, since_s=10):
    """Container states, heartbeat silence and the log lines of the last `since_s` seconds only
    (older lines would show faults of previous trials)."""
    ps = sh(["ps", "-a", "--format", "json"]).stdout.strip()
    states = {}
    for line in ps.splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        for d in (d if isinstance(d, list) else [d]):
            states[d.get("Service")] = d.get("State")
    logs = {s: sh(["logs", "--since", f"{int(since_s)}s", "--tail", "15", "--no-color", s]).stdout[-1500:]
            for s in SERVICES}
    return {"container_state": states, "heartbeat_silence_s": hb.silence(), "logs": logs}


def rule_supervisor(obs):
    """Baseline: the rule-based supervisor only knows R1 (process exited) and R2 (no heartbeat)."""
    for s, st in obs["container_state"].items():
        if st and st != "running":
            return {"cause": "agent_crash", "action": f"restart:{s}", "rule": "R1_exited"}
    silent = [a for a, v in obs["heartbeat_silence_s"].items() if v is None or v > 1.0]
    if silent:
        target = "edge-supervisor" if "reactive" in silent else "core-supervisor"
        return {"cause": "agent_hang", "action": f"restart:{target}", "rule": "R2_no_heartbeat"}
    return {"cause": "none", "action": "none", "rule": "-"}


PROMPT = """You supervise a home-care multi-agent system deployed as containers:
db (time-series store), core-broker and edge-broker (MQTT), edge-supervisor (runs the reactive
safety agent), core-supervisor (runs ingest, deliberative and interface agents).
Given the observation, name the ROOT CAUSE and ONE recovery action.
Causes: {causes}. Actions: {actions}.
Answer only JSON: {{"cause": "...", "action": "...", "explanation": "one sentence for the caregiver"}}
Observation:
{obs}"""


def think_flag(model, mode="auto"):
    """Thinking models (qwen3, deepseek-r1) answer far slower with reasoning on; switch it off."""
    if mode == "on":
        return True
    if mode == "off":
        return False
    return False if model.startswith(("qwen3", "deepseek-r1")) else None


def cognitive_supervisor(obs, model, url, think=None):
    req_body = {"model": model, "prompt": PROMPT.format(causes=CAUSES, actions=ACTIONS,
                                                        obs=json.dumps(obs)[:6000]),
                "stream": False, "format": "json", "options": {"temperature": 0}}
    if think is not None:
        req_body["think"] = think
    body = json.dumps(req_body).encode()
    req = urllib.request.Request(url + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(r.read())
    dt = time.time() - t0
    try:
        ans = json.loads(out.get("response", "{}"))
    except Exception:
        ans = {}
    ans["valid_action"] = ans.get("action") in ACTIONS  # deterministic whitelist check
    ans["latency_s"] = dt
    return ans


def wait_healthy(hb, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = hb.silence()
        if all(v is not None and v < 1.0 for v in s.values()):
            return time.time() - t0
        time.sleep(0.5)
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen2.5:3b")
    p.add_argument("--ollama", default="http://localhost:11434")
    p.add_argument("--trials", type=int, default=20, help="trials per fault type")
    p.add_argument("--out", default=None, help="default: results/E5/<model>")
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--think", choices=["auto", "on", "off"], default="auto")
    p.add_argument("--load", action="store_true", help="run the sensor fleet during the campaign")
    p.add_argument("--max-trials", type=int, default=None, help="stop after this many trials (short checks)")
    a = p.parse_args()
    tag = a.model.replace(":", "_").replace("/", "_") + ("_load" if a.load else "")
    a.out = a.out or os.path.join("results", "E5", tag)
    os.makedirs(a.out, exist_ok=True)
    log = open(os.path.join(a.out, "trials.jsonl"), "a")
    think = think_flag(a.model, a.think)
    hb = Heartbeats(port_core=None, port_edge=1884)
    print("waiting for a healthy stack...", wait_healthy(hb, 120))
    # warm-up: the first call loads the model into the GPU (tens of seconds); it is not a trial
    t0 = time.time()
    try:
        cognitive_supervisor(observe(hb), a.model, a.ollama, think)
    except Exception as e:
        print("warm-up failed:", repr(e))
    warm = time.time() - t0
    print(f"model {a.model} loaded in {warm:.1f}s (think={think})")
    loadgen, stop_file = None, os.path.join(a.out, "STOP")
    if a.load:
        if os.path.exists(stop_file):
            os.remove(stop_file)
        rid = f"E5load_{tag}_{int(time.time())}"
        cin = a.out.replace(os.sep, "/")  # same relative path inside the container (/app/results)
        loadgen = subprocess.Popen(COMPOSE + ["run", "--build", "--rm", "-T", "loadgen", "python", "-m", "tb.sensors",
                                              "--host", "edge-broker", "--port", "1883", "--sensors", "100",
                                              "--duration", "36000", "--warmup", "3", "--run-id", rid,
                                              "--out", cin + "/load", "--stop-file", cin + "/STOP"])
        time.sleep(20)  # let the fleet connect and stabilise before the first fault
        print("sensor fleet running:", rid)
    plan = [f for f in CAUSES for _ in range(a.trials)]
    random.Random(a.seed).shuffle(plan)
    if a.max_trials:
        plan = plan[:a.max_trials]
    for i, fault in enumerate(plan, 1):
        inject, recover, expected = FAULTS[fault]
        sh(inject)
        t_fault = time.time()
        time.sleep(5)
        obs = observe(hb, since_s=time.time() - t_fault + 1)
        rule = rule_supervisor(obs)
        try:
            cog = cognitive_supervisor(obs, a.model, a.ollama, think)
        except Exception as e:
            cog = {"error": repr(e)}
        sh(recover)
        rec = wait_healthy(hb, 90)
        row = {"trial": i, "fault": fault, "expected_action": expected, "t_fault": t_fault,
               "t_recovered": time.time(), "rule": rule, "cognitive": cog, "model": a.model,
               "think": think, "load": a.load, "warmup_s": warm, "observation": obs,
               "rule_cause_ok": rule["cause"] == fault, "rule_action_ok": rule["action"] == expected,
               "cog_cause_ok": cog.get("cause") == fault, "cog_action_ok": cog.get("action") == expected,
               "recovery_s": rec}
        log.write(json.dumps(row) + "\n")
        log.flush()
        print(i, fault, "rule:", row["rule_cause_ok"], "llm:", row["cog_cause_ok"],
              f"{cog.get('latency_s', 0):.1f}s")
        time.sleep(3)
    if loadgen:
        open(stop_file, "w").write("stop")
        try:
            loadgen.wait(timeout=120)
        except subprocess.TimeoutExpired:
            loadgen.kill()
        print("sensor fleet stopped; alerts in", os.path.join(a.out, "load.events.csv"))
    print("done:", os.path.join(a.out, "trials.jsonl"))


if __name__ == "__main__":
    main()
