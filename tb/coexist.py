"""Coexistence check (P1-cog): repeats the portability check P1 (100 sensors, 10 runs of 20 s)
while the cognitive supervisor works continuously next to the other agents, with no injected
faults. Compares the reactive agent's alert latency with the P1 baseline and records every
proposal of the language model (a proposal other than "none" is a false alarm; none is executed).

Runs on the host next to the layered deployment (docker compose) and a local Ollama server.
usage:
  python -m tb.coexist --model qwen2.5:3b --reps 10
  python -m tb.coexist --model llama3.1:8b --reps 10
Writes results/P1_cog/<model>/runs.jsonl (from tb.p1) and results/P1_cog/<model>/llm_calls.jsonl.
"""
import argparse
import json
import os
import subprocess
import threading
import time

from tb.e5_cognitive import COMPOSE, Heartbeats, cognitive_supervisor, observe, think_flag, wait_healthy


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen2.5:3b")
    p.add_argument("--ollama", default="http://localhost:11434")
    p.add_argument("--reps", type=int, default=10)
    p.add_argument("--think", choices=["auto", "on", "off"], default="auto")
    p.add_argument("--pause", type=float, default=1.0, help="seconds between two diagnoses")
    a = p.parse_args()
    tag = a.model.replace(":", "_").replace("/", "_")
    out = os.path.join("results", "P1_cog", tag)
    os.makedirs(out, exist_ok=True)
    think = think_flag(a.model, a.think)
    hb = Heartbeats(port_core=None, port_edge=1884)
    print("waiting for a healthy stack...", wait_healthy(hb, 120))
    t0 = time.time()
    cognitive_supervisor(observe(hb), a.model, a.ollama, think)  # warm-up (loads the model)
    print(f"model {a.model} loaded in {time.time() - t0:.1f}s (think={think})")

    stop = threading.Event()
    calls = open(os.path.join(out, "llm_calls.jsonl"), "a")

    def loop():
        k = 0
        while not stop.is_set():
            t = time.time()
            try:
                obs = observe(hb)
                cog = cognitive_supervisor(obs, a.model, a.ollama, think)
            except Exception as e:
                cog = {"error": repr(e)}
            k += 1
            calls.write(json.dumps({"call": k, "t": t, "model": a.model, "cognitive": cog}) + "\n")
            calls.flush()
            stop.wait(a.pause)

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    time.sleep(5)
    cin = out.replace(os.sep, "/")
    subprocess.run(COMPOSE + ["run", "--build", "--rm", "-T", "loadgen", "python", "-m", "tb.p1", "--host", "edge-broker",
                              "--port", "1883", "--reps", str(a.reps), "--out", cin], check=True)
    stop.set()
    th.join(timeout=150)
    print("done:", os.path.join(out, "runs.jsonl"), "and", os.path.join(out, "llm_calls.jsonl"))


if __name__ == "__main__":
    main()
