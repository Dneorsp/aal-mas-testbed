"""Deployment builder and single-run orchestrator.

Deployments (same rule, same store, same queries; only the placement/coupling changes):
  mono   one broker + one monolithic process (everything sequential)
  hybrid edge broker (sensors, actuators, reactive agent) bridged over an emulated LAN
         link to a core broker (ingest, deliberative, interface agents); the bridge
         stores and forwards when the link is down
  cloud  every agent behind an emulated WAN link; sensors and actuators talk directly
         to the remote broker (cloud-centric)

The system under test is pinned to CPU 0; load generator and link emulators to CPU 1.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import psycopg

from tb.common import PG_DSN, SCHEMA

PY = sys.executable
SUT_CPU = os.environ.get("TB_SUT_CPU", "0")
GEN_CPU = os.environ.get("TB_GEN_CPU", "1")
LAN = {"delay_ms": 0.5, "jitter_ms": 0.1}
WAN = {"delay_ms": float(os.environ.get("TB_WAN_DELAY_MS", 20)),
       "jitter_ms": float(os.environ.get("TB_WAN_JITTER_MS", 5))}


def pin(cpu, cmd):
    return ["taskset", "-c", cpu] + cmd


class Deployment:
    def __init__(self, kind, policy="none", workdir=None):
        self.kind, self.policy = kind, policy
        self.dir = workdir or tempfile.mkdtemp(prefix=f"tb-{kind}-")
        self.procs = []
        self.down_flag = os.path.join(self.dir, "link.down")
        self.pids_files = {}

    # ---------- helpers ----------
    def _spawn(self, cmd, cpu, name):
        log = open(os.path.join(self.dir, f"{name}.log"), "w")
        p = subprocess.Popen(pin(cpu, cmd), stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True)
        self.procs.append(p)
        return p

    def _broker(self, port, name, bridge=None):
        conf = os.path.join(self.dir, f"{name}.conf")
        lines = [f"listener {port} 127.0.0.1", "allow_anonymous true", "persistence false",
                 "log_dest stderr", "log_type error"]
        if bridge:
            lines += ["max_queued_messages 200000", "queue_qos0_messages true",
                      f"connection {name}-bridge", f"address 127.0.0.1:{bridge['port']}",
                      f"clientid {name}-bridge", "cleansession false", "keepalive_interval 5",
                      "restart_timeout 1", "try_private false",
                      "topic aal/+/sensor/# out 0", "topic aal/+/alert/# out 0",
                      "topic aal/+/agent/# in 0"]
        open(conf, "w").write("\n".join(lines) + "\n")
        self._spawn(["mosquitto", "-c", conf], SUT_CPU, name)

    def _link(self, listen, target, prof, name):
        self._spawn([PY, "-m", "tb.netlink", "--listen", str(listen), "--target", str(target),
                     "--delay-ms", str(prof["delay_ms"]), "--jitter-ms", str(prof["jitter_ms"]),
                     "--down-flag", self.down_flag], GEN_CPU, name)

    def _supervisor(self, name, port, agents):
        spec = [{"agent": ag, "cmd": pin(SUT_CPU, cmd)} for ag, cmd in agents]
        spec_path = os.path.join(self.dir, f"{name}.spec.json")
        json.dump(spec, open(spec_path, "w"))
        pids = os.path.join(self.dir, f"{name}.pids.json")
        self.pids_files[name] = pids
        self._spawn([PY, "-m", "tb.supervisor", "--spec", spec_path, "--port", str(port),
                     "--policy", "rules" if self.policy == "ha" else self.policy, "--log", os.path.join(self.dir, f"{name}.sup.csv"),
                     "--pids", pids], SUT_CPU, f"{name}-supervisor")

    @staticmethod
    def _agent(role, port):
        return [PY, "-m", "tb.agents", role, "--port", str(port)]

    # ---------- topology ----------
    def start(self):
        if self.kind == "mono":
            self._broker(1883, "broker")
            time.sleep(0.5)
            self._supervisor("node", 1883, [("monolith", [PY, "-m", "tb.monolith", "--port", "1883"])])
            self.sensor_port = self.act_port = 1883
        elif self.kind in ("hybrid", "edgecloud"):
            # hybrid: core in the home LAN; edgecloud: same layers, core in the cloud (WAN)
            self._broker(1883, "core")
            self._link(3883, 1883, LAN if self.kind == "hybrid" else WAN,
                       "lan-link" if self.kind == "hybrid" else "wan-link")
            time.sleep(0.4)
            self._broker(1884, "edge", bridge={"port": 3883})
            time.sleep(0.5)
            if self.policy == "ha":  # two reactive instances share the role (takeover)
                self._supervisor("edge", 1884, [
                    (f"reactive-{x}", self._agent("reactive", 1884) + ["--ha", "--agent-id",
                                                                     f"reactive-{x}"])
                    for x in ("a", "b")])
            else:
                self._supervisor("edge", 1884, [("reactive", self._agent("reactive", 1884))])
            self._supervisor("core", 1883, [(r, self._agent(r, 1883))
                                             for r in ("ingest", "deliberative", "interface")])
            self.sensor_port = self.act_port = 1884
        elif self.kind == "cloud":
            self._broker(1883, "cloud")
            self._link(2883, 1883, WAN, "wan-link")
            time.sleep(0.5)
            self._supervisor("cloud", 1883, [(r, self._agent(r, 1883))
                                              for r in ("reactive", "ingest", "deliberative",
                                                        "interface")])
            self.sensor_port = self.act_port = 2883
        else:
            raise ValueError(self.kind)
        self.wait_ready()
        return self

    EXPECTED = {"mono": {1883: ["monolith"]},
                "hybrid": {1884: ["reactive"], 1883: ["ingest", "deliberative", "interface"]},
                "edgecloud": {1884: ["reactive"], 1883: ["ingest", "deliberative", "interface"]},
                "cloud": {1883: ["reactive", "ingest", "deliberative", "interface"]}}

    def wait_ready(self, timeout=15.0):
        """Readiness: every agent's heartbeat must be visible on its broker."""
        from tb.common import T_HEARTBEAT_ALL, loads, make_client
        expected = dict(self.EXPECTED[self.kind])
        if self.kind == "hybrid" and self.policy == "ha":
            expected[1884] = ["reactive-a", "reactive-b"]
        for port, agents in expected.items():
            seen = set()
            c = make_client(f"ready-{time.time_ns()}", "127.0.0.1", port)
            c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe(T_HEARTBEAT_ALL)
            c.on_message = lambda cl, u, m, seen=seen: seen.add(loads(m.payload)["agent"])
            c.loop_start()
            t0 = time.monotonic()
            while time.monotonic() - t0 < timeout and not set(agents) <= seen:
                time.sleep(0.1)
            c.loop_stop()
            c.disconnect()
            if not set(agents) <= seen:
                raise RuntimeError(f"agents not ready on {port}: {set(agents) - seen}")
        time.sleep(1.0)

    def pid_of(self, agent):
        for f in self.pids_files.values():
            try:
                d = json.load(open(f))
            except Exception:
                continue
            if agent in d:
                return d[agent]
        return None

    def link_down(self):
        open(self.down_flag, "w").close()

    def link_up(self):
        if os.path.exists(self.down_flag):
            os.remove(self.down_flag)

    def stop(self):
        for p in reversed(self.procs):
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for p in self.procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        subprocess.run(["pkill", "-9", "-f", r"python3 -m tb\.(agents|monolith|supervisor|netlink) "],
                       check=False)
        subprocess.run(["pkill", "-9", "-x", "mosquitto"], check=False)
        time.sleep(0.5)


def cleanup():
    """Kill leftovers of any previous run so every run starts from a clean host."""
    subprocess.run(["pkill", "-9", "-f", r"python3 -m tb\.(agents|monolith|supervisor|netlink|sensors) "],
                   check=False)
    subprocess.run(["pkill", "-9", "-x", "mosquitto"], check=False)
    for d in os.listdir(tempfile.gettempdir()):
        if d.startswith("tb-"):
            shutil.rmtree(os.path.join(tempfile.gettempdir(), d), ignore_errors=True)
    time.sleep(0.3)


def reset_store():
    with psycopg.connect(PG_DSN, autocommit=True) as conn:
        conn.execute(SCHEMA)
        conn.execute("TRUNCATE telemetry")


def stored_count(run_id):
    with psycopg.connect(PG_DSN, autocommit=True) as conn:
        return conn.execute("SELECT count(*) FROM telemetry WHERE run_id=%s AND sid<>'probe'",
                            (run_id,)).fetchone()[0]


def sample_resources(stop, out_csv, period=0.5):
    """Samples utilisation of the system-under-test CPU and the resident memory of the SUT
    processes (brokers, agents, supervisors, PostgreSQL)."""
    import csv as _csv
    import psutil
    cpu = int(SUT_CPU)
    with open(out_csv, "w", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["t_ns", "cpu_sut_pct", "rss_mb", "rss_db_mb"])
        psutil.cpu_percent(percpu=True)
        while not stop.wait(period):
            util = psutil.cpu_percent(percpu=True)[cpu]
            rss = rss_db = 0
            for p in psutil.process_iter(["name", "cmdline", "memory_info"]):
                try:
                    cmd = " ".join(p.info["cmdline"] or [])
                    mem = p.info["memory_info"].rss / 2**20
                except Exception:
                    continue
                if p.info["name"] == "mosquitto" or any(x in cmd for x in (
                        "-m tb.agents", "-m tb.monolith", "-m tb.supervisor")):
                    rss += mem
                elif (p.info["name"] or "").startswith("postgres"):
                    rss_db += mem
            w.writerow([time.time_ns(), util, round(rss, 1), round(rss_db, 1)])


def run_once(kind, run_id, outdir, sensors=100, rate=1.0, duration=20.0, warmup=3.0,
             policy="none", actions=(), keep_dir=False, resources=False):
    """actions: list of (seconds_after_load_start, callable(dep) -> dict) for faults/partitions."""
    os.makedirs(outdir, exist_ok=True)
    cleanup()
    reset_store()
    dep = Deployment(kind, policy).start()
    out = os.path.join(outdir, run_id)
    action_log = []

    def scheduler(t_start):
        for offset, fn in sorted(actions, key=lambda x: x[0]):
            delay = t_start + warmup + offset - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            rec = fn(dep) or {}
            rec.update({"offset_s": offset, "t_ns": time.time_ns()})
            action_log.append(rec)

    t0 = time.monotonic()
    th = threading.Thread(target=scheduler, args=(t0,), daemon=True)
    th.start()
    res_stop = threading.Event()
    if resources:
        rth = threading.Thread(target=sample_resources, args=(res_stop, out + ".resources.csv"),
                               daemon=True)
        rth.start()
    gen = subprocess.run(pin(GEN_CPU, [PY, "-m", "tb.sensors", "--port", str(dep.sensor_port),
                                       "--act-port", str(dep.act_port), "--sensors", str(sensors),
                                       "--rate", str(rate), "--duration", str(duration),
                                       "--warmup", str(warmup), "--run-id", run_id, "--out", out]),
                         capture_output=True, text=True)
    th.join(timeout=1)
    res_stop.set()
    dep.link_up()
    time.sleep(2.0)  # let buffered telemetry drain into the store
    try:
        stored = stored_count(run_id)
    except Exception:
        stored = None
    # keep supervisor logs
    for f in os.listdir(dep.dir):
        if f.endswith(".sup.csv"):
            shutil.copy(os.path.join(dep.dir, f), f"{out}.{f}")
    dep.stop()
    summ = json.load(open(out + ".summary.json")) if os.path.exists(out + ".summary.json") else {}
    summ.update({"deployment": kind, "policy": policy, "stored": stored,
                 "actions": action_log, "gen_rc": gen.returncode,
                 "gen_err": gen.stderr[-500:] if gen.returncode else ""})
    json.dump(summ, open(out + ".summary.json", "w"))
    if not keep_dir:
        shutil.rmtree(dep.dir, ignore_errors=True)
    return summ
