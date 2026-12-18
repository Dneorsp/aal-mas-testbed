"""Distributed deployment on real machines (P2). Runs from machine 3 (simulated home) against
an edge machine (edge broker + reactive agent) and a core machine (storage, deliberative and
interface agents, database, and an emulated WAN entry for the cloud-centric baseline).

Conditions (randomised order inside each repetition):
  hybrid_100, hybrid_1000   sensors and probe on the edge broker (layered architecture)
  cloud_100,  cloud_1000    sensors and probe on the core broker through the emulated WAN
  partition_100             layered architecture; the edge-core link is cut from s 6 to s 14

Latency is measured on machine 3 with a single clock (alert sent -> actuator order received),
so the clocks of the three machines do not need to be synchronised.
"""
import argparse
import json
import os
import random
import socket
import subprocess
import sys
import threading
import time

import psycopg

from tb.common import PG_DSN

CONDITIONS = ["hybrid_100", "hybrid_1000", "cloud_100", "cloud_1000", "partition_100"]


def link(ctl_host, ctl_port, cmd):
    with socket.create_connection((ctl_host, ctl_port), timeout=3) as s:
        s.sendall(cmd.encode() + b"\n")
        return s.recv(16).decode().strip()


def stored(run_id, wait_s=60):
    """Telemetry rows of this run in the core database; waits until the count stops growing
    (the bridge flushes its queue after a partition)."""
    last, stable, t0 = -1, 0, time.monotonic()
    while time.monotonic() - t0 < wait_s:
        with psycopg.connect(PG_DSN, autocommit=True) as c:
            n = c.execute("SELECT count(*) FROM telemetry WHERE run_id=%s AND sid<>'probe'",
                          (run_id,)).fetchone()[0]
        stable = stable + 1 if n == last else 0
        if stable >= 3:
            return n
        last = n
        time.sleep(1)
    return last


def run(cond, rep, a):
    kind, n = cond.split("_")
    n = int(n)
    run_id = f"P2{a.phase}_{cond}_rep{rep:02d}_{int(time.time())}"
    out = os.path.join(a.out, run_id)
    host, port = (a.core, a.wan_port) if kind == "cloud" else (a.edge, a.edge_port)
    duration = 24 if kind == "partition" else 20
    cmd = [sys.executable, "-m", "tb.sensors", "--host", host, "--port", str(port), "--sensors", str(n),
           "--duration", str(duration), "--warmup", "3", "--run-id", run_id, "--out", out]
    cut = {}
    if kind == "partition":
        def cutter():
            time.sleep(3 + 1 + 6)  # start-up + warm-up + about 6 s of measurement (exact times are logged)
            cut["down_ns"] = time.time_ns()
            cut["down"] = link(a.edge, a.ctl_port, "down")
            time.sleep(8)
            cut["up"] = link(a.edge, a.ctl_port, "up")
            cut["up_ns"] = time.time_ns()
        th = threading.Thread(target=cutter, daemon=True)
        th.start()
    subprocess.run(cmd, check=True)
    if kind == "partition":
        th.join(timeout=30)
        link(a.edge, a.ctl_port, "up")  # never leave the link down
    s = json.load(open(out + ".summary.json"))
    s.update({"exp": "P2", "phase": a.phase, "deployment": "cloud" if kind == "cloud" else "hybrid", "condition": cond,
              "rep": rep, "stored": stored(run_id), **cut})
    return s


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--edge", required=True, help="IP of the edge machine")
    p.add_argument("--core", required=True, help="IP of the core machine")
    p.add_argument("--edge-port", type=int, default=1883)
    p.add_argument("--wan-port", type=int, default=1885)
    p.add_argument("--ctl-port", type=int, default=7000)
    p.add_argument("--reps", type=int, default=10)
    p.add_argument("--conditions", default=",".join(CONDITIONS))
    p.add_argument("--out", default="results/P2")
    p.add_argument("--phase", default="A", help="A: core at home; B: core on the remote server (Cloudflare)")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    print("link state:", link(a.edge, a.ctl_port, "up"))
    conds = a.conditions.split(",")
    rng = random.Random(2026)
    log = open(os.path.join(a.out, "runs.jsonl"), "a")
    for rep in range(1, a.reps + 1):
        order = conds[:]
        rng.shuffle(order)
        for cond in order:
            s = run(cond, rep, a)
            log.write(json.dumps(s) + "\n")
            log.flush()
            print(f"{s['run_id']}: alerts {s['events_answered']}/{s['events']}, "
                  f"stored {s['stored']}/{s['telemetry_sent']}", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
