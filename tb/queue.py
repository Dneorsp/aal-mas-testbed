"""Resumable job queue for the full experimental campaign (each job = one block of reps)."""
import subprocess
import sys
import time

JOBS = [("E1", 1, 10), ("E1", 11, 10), ("E1", 21, 10),
        ("E3", 1, 30),
        ("E4", 1, 10), ("E4", 11, 10), ("E4", 21, 10),
        ("E2", 1, 5), ("E2", 6, 5)]
DONE = "results/queue_done.txt"

budget = float(sys.argv[1]) if len(sys.argv) > 1 else 100.0  # minutes
t0 = time.time()
done = set(open(DONE).read().split()) if __import__("os").path.exists(DONE) else set()
for exp, start, reps in JOBS:
    key = f"{exp}:{start}"
    if key in done:
        continue
    if (time.time() - t0) / 60 > budget:
        break
    print(time.strftime("%H:%M:%S"), "start", key, flush=True)
    r = subprocess.run([sys.executable, "-m", "tb.experiments", exp, "--reps", str(reps),
                        "--rep-start", str(start), "--out", f"results/{exp}"])
    if r.returncode == 0:
        open(DONE, "a").write(key + "\n")
print("queue pass finished; pending:",
      [f"{e}:{s}" for e, s, _ in JOBS if f"{e}:{s}" not in set(open(DONE).read().split())]
      if __import__("os").path.exists(DONE) else "all", flush=True)
