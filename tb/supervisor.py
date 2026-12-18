"""Supervisor agent (rule-based self-healing).

Spawns the agents of one node and watches them with two rules:
  R1  the agent process has exited                 -> restart it
  R2  no heartbeat from the agent for `hb_timeout` s -> kill and restart it (hang)
With --policy none it only spawns the agents (baseline without supervision).

Writes <log>.csv with: t_ns, agent, event (spawn|detect|restart), rule.
Writes <pids> as JSON {agent: pid} after every (re)spawn, for fault injection.
usage: python -m tb.supervisor --spec spec.json --port 1883 --policy rules --log L --pids P
spec.json: [{"agent": "reactive", "cmd": ["python3", "-m", "tb.agents", "reactive", ...]}]
"""
import argparse
import csv
import json
import os
import signal
import subprocess
import threading
import time

from tb.common import T_HEARTBEAT_ALL, loads, make_client, now_ns


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", required=True)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--policy", choices=["none", "rules"], default="rules")
    p.add_argument("--hb-timeout", type=float, default=1.0)
    p.add_argument("--log", required=True)
    p.add_argument("--pids", required=True)
    a = p.parse_args()
    spec = json.load(open(a.spec))

    procs, last_hb = {}, {}
    lock = threading.Lock()
    logf = open(a.log, "w", newline="")
    log = csv.writer(logf)
    log.writerow(["t_ns", "agent", "event", "rule"])

    def write_pids():
        tmp = a.pids + ".tmp"
        json.dump({k: v.pid for k, v in procs.items()}, open(tmp, "w"))
        os.replace(tmp, a.pids)

    def spawn(s):
        procs[s["agent"]] = subprocess.Popen(s["cmd"], env={**os.environ, **s.get("env", {})})
        last_hb[s["agent"]] = time.monotonic() + 3.0  # grace period while starting
        log.writerow([now_ns(), s["agent"], "spawn", ""])
        logf.flush()
        write_pids()

    def on_hb(client, userdata, msg):
        try:
            agent = loads(msg.payload)["agent"]
        except Exception:
            return
        with lock:
            last_hb[agent] = max(last_hb.get(agent, 0), time.monotonic())

    c = make_client(f"supervisor-{now_ns()}", a.host, a.port)
    c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe(T_HEARTBEAT_ALL, qos=0)
    c.on_message = on_hb
    c.loop_start()

    for s in spec:
        spawn(s)

    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    try:
        while not stopping.is_set():
            time.sleep(0.05)
            if a.policy == "none":
                continue
            for s in spec:
                name = s["agent"]
                pr = procs[name]
                rule = None
                if pr.poll() is not None:
                    rule = "R1_exited"
                else:
                    with lock:
                        silent = time.monotonic() - last_hb.get(name, 0)
                    if silent > a.hb_timeout:
                        rule = "R2_no_heartbeat"
                if rule:
                    log.writerow([now_ns(), name, "detect", rule])
                    if pr.poll() is None:
                        pr.kill()
                        pr.wait()
                    spawn(s)
                    log.writerow([now_ns(), name, "restart", rule])
                    logf.flush()
    finally:
        for pr in procs.values():
            if pr.poll() is None:
                pr.terminate()
        for pr in procs.values():
            try:
                pr.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pr.kill()
        c.loop_stop()
        logf.close()


if __name__ == "__main__":
    main()
