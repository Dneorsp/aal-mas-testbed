"""Experiment protocols E1-E4 (and P1). Each run is independent: fresh deployment, empty
store, randomised order of conditions inside every repetition block.

usage: python -m tb.experiments E1 --reps 30 --out results/E1 [--rep-start 1]
"""
import argparse
import itertools
import json
import os
import random
import signal
import time

import tb.deploy as D
from tb.deploy import run_once

DEPLOYMENTS = ["mono", "hybrid", "cloud"]


def conditions(exp):
    if exp == "E1":  # reactivity vs fleet size (1 msg/s per sensor)
        return [dict(kind=k, sensors=n, rate=1.0) for k, n in
                itertools.product(DEPLOYMENTS, [10, 100, 500, 1000])]
    if exp == "E2":  # saturation: total offered load 1000..8000 msg/s
        return [dict(kind=k, sensors=1000, rate=r) for k, r in
                itertools.product(DEPLOYMENTS, [1, 2, 4, 6, 8])]
    if exp == "E3":  # autonomy: link edge-core (hybrid) or home-cloud (cloud) lost 8 s
        return [dict(kind=k, sensors=100, rate=1.0, fault="partition") for k in ("hybrid", "cloud")]
    if exp == "E4":  # self-healing / role takeover under crash (kill -9) and hang (SIGSTOP)
        h = dict(sensors=100, rate=1.0)
        return [dict(kind="mono", fault="kill:monolith", policy="none", **h),
                dict(kind="mono", fault="kill:monolith", policy="rules", **h),
                dict(kind="hybrid", fault="kill:reactive", policy="none", **h),
                dict(kind="hybrid", fault="kill:reactive", policy="rules", **h),
                dict(kind="hybrid", fault="kill:reactive-a", policy="ha", **h),
                dict(kind="hybrid", fault="freeze:reactive", policy="rules", **h),
                dict(kind="hybrid", fault="freeze:reactive-a", policy="ha", **h),
                dict(kind="hybrid", fault="kill:ingest", policy="none", **h),
                dict(kind="hybrid", fault="kill:ingest", policy="rules", **h)]
    if exp == "E2R":  # resource footprint of each deployment under load
        return [dict(kind=k, sensors=1000, rate=r, resources=True) for k, r in
                itertools.product(DEPLOYMENTS, [1, 4, 8])]
    if exp == "E6":  # location of the layers: core at home (LAN), core in the cloud, everything in the cloud
        return ([dict(kind=k, sensors=n, rate=1.0) for k, n in
                 itertools.product(("hybrid", "edgecloud", "cloud"), (100, 1000))] +
                [dict(kind="edgecloud", sensors=100, rate=1.0, fault="partition")])
    if exp == "S1":  # sensitivity of the cloud baseline to the emulated WAN delay (per direction)
        return ([dict(kind="cloud", sensors=100, rate=1.0, wan=w) for w in (5, 10, 20, 40)] +
                [dict(kind="hybrid", sensors=100, rate=1.0)])
    raise ValueError(exp)


def make_actions(fault):
    if not fault:
        return []
    if fault == "partition":
        def down(dep):
            dep.link_down()
            return {"action": "link_down"}

        def up(dep):
            dep.link_up()
            return {"action": "link_up"}
        return [(6.0, down), (14.0, up)]
    if fault.startswith(("kill:", "freeze:")):
        kind, target = fault.split(":", 1)
        sig = signal.SIGKILL if kind == "kill" else signal.SIGSTOP

        def inject(dep):
            pid = dep.pid_of(target)
            if pid:
                os.kill(pid, sig)
            return {"action": kind, "target": target, "pid": pid}
        return [(6.0, inject)]
    raise ValueError(fault)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("exp")
    p.add_argument("--reps", type=int, default=30)
    p.add_argument("--rep-start", type=int, default=1)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=2026)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    duration = a.duration or {"E1": 20, "E2": 20, "E3": 24, "E4": 24, "E2R": 20, "S1": 20, "E6": 24}[a.exp]
    conds = conditions(a.exp)
    log = open(os.path.join(a.out, "runs.jsonl"), "a")
    for rep in range(a.rep_start, a.rep_start + a.reps):
        rnd = random.Random(a.seed * 1000 + rep)
        order = conds[:]
        rnd.shuffle(order)
        for c in order:
            if "wan" in c:  # S1: WAN delay of this condition, jitter = 25 % of the delay
                D.WAN["delay_ms"], D.WAN["jitter_ms"] = float(c["wan"]), c["wan"] / 4
            else:
                D.WAN["delay_ms"], D.WAN["jitter_ms"] = 20.0, 5.0
            tag = "_".join(str(c.get(k)) for k in ("kind", "sensors", "rate", "wan", "fault", "policy")
                           if c.get(k) is not None).replace(":", "-")
            run_id = f"{a.exp}_{tag}_rep{rep:02d}"
            for attempt in range(3):
                try:
                    s = run_once(c["kind"], run_id, a.out, sensors=c["sensors"], rate=c["rate"],
                                 duration=duration, policy=c.get("policy", "none"),
                                 actions=make_actions(c.get("fault")),
                                 resources=c.get("resources", False))
                    s.update({"exp": a.exp, "rep": rep, "attempt": attempt, **c})
                    break
                except Exception as e:  # infrastructure failure: retry the run
                    s = {"exp": a.exp, "rep": rep, "run_id": run_id, "error": repr(e), **c}
                    time.sleep(2)
            log.write(json.dumps(s) + "\n")
            log.flush()
            print(time.strftime("%H:%M:%S"), run_id, s.get("events_answered"), "/",
                  s.get("events"), "stored", s.get("stored"), "/", s.get("telemetry_sent"),
                  s.get("error", ""), flush=True)


if __name__ == "__main__":
    main()
