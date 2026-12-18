"""Measures the round-trip time from this machine to several public cloud regions, to check that
the WAN delay emulated for the cloud-centric baseline (20 ms per direction, about 40 ms RTT) is
realistic. The time of a TCP handshake to a regional service endpoint is about one RTT.

usage: python -m tb.rtt --n 30 --out results/RTT
       python -m tb.rtt --mqtt localhost:11883 --n 100 --out results/RTT
With --mqtt, it measures the round trip to a given MQTT broker (for example the core server reached
through a Cloudflare tunnel): the client publishes a message and times how long it takes to receive
it back from the broker (client -> broker -> client, one round trip).
"""
import argparse
import json
import os
import socket
import statistics
import time

# Regional (not anycast) endpoints of Amazon EC2; one per region.
REGIONS = {
    "aws mx-central-1 (Querétaro)": "ec2.mx-central-1.amazonaws.com",
    "aws us-east-1 (Virginia)": "ec2.us-east-1.amazonaws.com",
    "aws us-east-2 (Ohio)": "ec2.us-east-2.amazonaws.com",
    "aws us-west-2 (Oregón)": "ec2.us-west-2.amazonaws.com",
    "aws ca-central-1 (Montreal)": "ec2.ca-central-1.amazonaws.com",
    "aws sa-east-1 (São Paulo)": "ec2.sa-east-1.amazonaws.com",
}


def handshake_ms(host, port=443, timeout=3.0):
    addr = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
    t0 = time.perf_counter()
    with socket.create_connection(addr, timeout=timeout):
        pass
    return (time.perf_counter() - t0) * 1000


def mqtt_rtt(target, n):
    import threading
    import paho.mqtt.client as mqtt
    host, port = target.rsplit(":", 1)
    got, ev, sent, ready = {}, threading.Event(), {}, threading.Event()
    topic = f"aal/sys/rtt/{os.getpid()}"

    def on_msg(c, u, m):
        got[int(m.payload)] = time.perf_counter()
        ev.set()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"rtt-{os.getpid()}")
    c.on_message = on_msg
    c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe(topic, qos=0)
    c.on_subscribe = lambda cl, u, mid, rc, pr: ready.set()
    c.connect(host, int(port), 10)
    c.loop_start()
    ready.wait(15)
    time.sleep(0.5)
    for k in range(n):
        ev.clear()
        sent[k] = time.perf_counter()
        c.publish(topic, str(k), qos=0)
        ev.wait(3)
        time.sleep(0.2)
    c.loop_stop()
    xs = sorted((got[k] - sent[k]) * 1000 for k in sent if k in got)
    r = {"region": f"MQTT {target}", "host": target, "n": len(xs), "lost": n - len(xs)}
    if xs:
        r.update({"median_ms": round(statistics.median(xs), 1), "p95_ms": round(xs[int(0.95 * (len(xs) - 1))], 1),
                  "min_ms": round(xs[0], 1)})
    return r


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--out", default="results/RTT")
    p.add_argument("--mqtt", default="", help="host:port of an MQTT broker to measure (e.g. localhost:11883)")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.mqtt:
        r = mqtt_rtt(a.mqtt, a.n)
        print(r)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        json.dump({"time": stamp, "rows": [r]}, open(os.path.join(a.out, f"rtt_mqtt_{stamp}.json"), "w"),
                  ensure_ascii=False, indent=1)
        return
    rows = []
    for name, host in REGIONS.items():
        xs = []
        for _ in range(a.n):
            try:
                xs.append(handshake_ms(host))
            except OSError:
                pass
            time.sleep(0.2)
        if xs:
            xs.sort()
            r = {"region": name, "host": host, "n": len(xs), "median_ms": round(statistics.median(xs), 1),
                 "p95_ms": round(xs[int(0.95 * (len(xs) - 1))], 1), "min_ms": round(xs[0], 1)}
        else:
            r = {"region": name, "host": host, "n": 0}
        rows.append(r)
        print(r, flush=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    with open(os.path.join(a.out, f"rtt_{stamp}.json"), "w") as f:
        json.dump({"time": stamp, "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
