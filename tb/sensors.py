"""Load generator (virtual sensor fleet) and critical-event probe.

- N virtual sensors publish telemetry at `rate` Hz each (temperature, humidity, light,
  presence), spread over several MQTT clients (100 sensors per client).
- A probe sensor publishes a critical event (fall) every `probe_period` seconds and
  measures the perception-action latency: time from publishing the event to receiving
  the actuator command carrying the same event id. Both timestamps come from the same
  clock, so no clock synchronisation is needed.

Writes <out>.events.csv (one row per critical event) and <out>.summary.json.
"""
import argparse
import csv
import json
import os
import random
import threading
import time

from tb.common import (T_ACTUATOR_ALL, T_ALERT, T_TELEMETRY, dumps, loads, make_client, now_ns)

KINDS = ("temp", "hum", "light", "presence")


def fleet_worker(idx, host, port, sids, rate, run_id, stop, counter, lock):
    c = make_client(f"fleet-{run_id}-{idx}", host, port)
    c.loop_start()
    t0 = time.monotonic()
    while not c.is_connected() and time.monotonic() - t0 < 10:
        time.sleep(0.01)
    n = len(sids)
    if n == 0:
        return
    interval = 1.0 / (rate * n)
    seq = 0
    nxt = time.monotonic() + random.random() * interval
    sent = 0
    while not stop.is_set():
        now = time.monotonic()
        if now < nxt:
            time.sleep(min(nxt - now, 0.01))
            continue
        sid, room = sids[seq % n]
        kind = KINDS[seq % len(KINDS)]
        val = round(random.gauss(23.0, 1.5), 2) if kind == "temp" else round(random.random(), 3)
        msg = {"sid": sid, "room": room, "k": kind, "v": val, "seq": seq, "t": now_ns(), "r": run_id}
        c.publish(T_TELEMETRY.format(room=room, sid=sid), dumps(msg), qos=0)
        seq += 1
        sent += 1
        nxt += interval
        if nxt < now - 1.0:  # generator fell behind: do not burst, resync
            nxt = now
    with lock:
        counter[0] += sent
    time.sleep(0.2)
    c.loop_stop()
    c.disconnect()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--act-port", type=int, default=None, help="broker port where actuators listen")
    p.add_argument("--sensors", type=int, default=100)
    p.add_argument("--rate", type=float, default=1.0)
    p.add_argument("--duration", type=float, default=20.0)
    p.add_argument("--warmup", type=float, default=3.0)
    p.add_argument("--probe-period", type=float, default=0.5)
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("--run-id", required=True)
    p.add_argument("--stop-file", default="", help="end the run early when this file exists")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    act_port = a.act_port or a.port

    stop = threading.Event()
    counter, lock = [0], threading.Lock()
    rooms = max(1, a.sensors // 10)
    sids = [(f"s{i:05d}", f"r{(i % rooms) + 1:02d}") for i in range(a.sensors)]
    chunks = [sids[i:i + 100] for i in range(0, len(sids), 100)]
    workers = [threading.Thread(target=fleet_worker, daemon=True,
                                args=(k, a.host, a.port, ch, a.rate, a.run_id, stop, counter, lock))
               for k, ch in enumerate(chunks)]
    for w in workers:
        w.start()

    events = {}  # eid -> [t_sent_ns, t_recv_ns]
    ev_lock = threading.Lock()

    def on_act(client, userdata, msg):
        t = now_ns()
        try:
            d = loads(msg.payload)
        except Exception:
            return
        eid = d.get("eid")
        with ev_lock:
            if eid in events and events[eid][1] is None:
                events[eid][1] = t

    act = make_client(f"act-probe-{a.run_id}", a.host, act_port)
    act.on_connect = lambda c, u, f, rc, pr: c.subscribe(T_ACTUATOR_ALL, qos=0)
    act.on_message = on_act
    act.loop_start()
    pub = make_client(f"probe-{a.run_id}", a.host, a.port)
    pub.loop_start()
    t0 = time.monotonic()
    while not (act.is_connected() and pub.is_connected()) and time.monotonic() - t0 < 15:
        time.sleep(0.01)

    time.sleep(a.warmup)
    start_wall = now_ns()
    t_end = time.monotonic() + a.duration
    k = 0
    while time.monotonic() < t_end:
        if a.stop_file and k % 10 == 0 and os.path.exists(a.stop_file):
            break
        eid = f"{a.run_id}-{k}"
        t = now_ns()
        with ev_lock:
            events[eid] = [t, None]
        msg = {"sid": "probe", "room": "r00", "k": "fall", "v": 1.0, "seq": k, "t": t,
               "r": a.run_id, "eid": eid, "crit": 1}
        pub.publish(T_ALERT.format(room="r00", sid="probe"), dumps(msg), qos=0)
        k += 1
        time.sleep(a.probe_period)
    end_wall = now_ns()
    stop.set()
    for w in workers:
        w.join(timeout=5)
    time.sleep(a.timeout)
    act.loop_stop()
    pub.loop_stop()

    with open(a.out + ".events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["eid", "t_sent_ns", "t_recv_ns", "latency_ms"])
        for eid, (ts, tr) in events.items():
            lat = (tr - ts) / 1e6 if tr is not None and (tr - ts) / 1e9 <= a.timeout else ""
            w.writerow([eid, ts, tr if tr else "", lat])
    lats = sorted((tr - ts) / 1e6 for ts, tr in events.values()
                  if tr is not None and (tr - ts) / 1e9 <= a.timeout)
    summary = {
        "run_id": a.run_id, "sensors": a.sensors, "rate": a.rate, "duration": a.duration,
        "telemetry_sent": counter[0], "events": len(events), "events_answered": len(lats),
        "start_ns": start_wall, "end_ns": end_wall,
    }
    with open(a.out + ".summary.json", "w") as f:
        json.dump(summary, f)


if __name__ == "__main__":
    main()
