"""Portability check (P1): runs a reduced E1 (N=100 sensors, 10 runs) against an already
running layered deployment (docker compose) and writes results/P1/runs.jsonl."""
import argparse
import json
import os
import subprocess
import sys
import time

import psycopg

from tb.common import PG_DSN


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default=os.environ.get("TB_EDGE_HOST", "edge-broker"))
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--reps", type=int, default=10)
    p.add_argument("--sensors", type=int, default=100)
    p.add_argument("--out", default="results/P1")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    log = open(os.path.join(a.out, "runs.jsonl"), "a")
    for rep in range(1, a.reps + 1):
        run_id = f"P1_hybrid_{a.sensors}_rep{rep:02d}_{int(time.time())}"
        out = os.path.join(a.out, run_id)
        subprocess.run([sys.executable, "-m", "tb.sensors", "--host", a.host, "--port", str(a.port),
                        "--sensors", str(a.sensors), "--duration", "20", "--warmup", "3",
                        "--run-id", run_id, "--out", out], check=True)
        time.sleep(2)
        with psycopg.connect(PG_DSN, autocommit=True) as c:
            stored = c.execute("SELECT count(*) FROM telemetry WHERE run_id=%s AND sid<>'probe'",
                               (run_id,)).fetchone()[0]
        s = json.load(open(out + ".summary.json"))
        s.update({"deployment": "hybrid", "stored": stored, "rep": rep, "exp": "P1"})
        log.write(json.dumps(s) + "\n")
        log.flush()
        print(run_id, s["events_answered"], "/", s["events"], "stored", stored, "/", s["telemetry_sent"])


if __name__ == "__main__":
    main()
