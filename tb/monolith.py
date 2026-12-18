"""Monolithic baseline: a single process does everything sequentially for every message,
as in a classic local controller: receive -> store (one write per message) -> evaluate
the rule -> act, plus the periodic deliberation/analytics in the same execution thread.

It uses the same rule, the same store and the same queries as the layered architecture;
only the deployment (coupling) changes.
"""
import argparse
import threading
import time
from datetime import datetime, timezone

import psycopg

from tb.agents import deliberate
from tb.common import (PG_DSN, SCHEMA, T_ACTUATOR, T_ALERT_ALL, T_DECISION, T_TELEMETRY_ALL, dumps,
                       heartbeat_loop, is_critical, loads, make_client, now_ns)

INSERT = ("INSERT INTO telemetry (ts, run_id, room, sid, kind, value, seq) "
          "VALUES (%s, %s, %s, %s, %s, %s, %s)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--agent-id", default="monolith")
    p.add_argument("--period", type=float, default=2.0)
    a = p.parse_args()

    conn = psycopg.connect(PG_DSN, autocommit=True)
    conn.execute(SCHEMA)
    state = {"last_delib": time.monotonic()}

    def on_msg(client, userdata, msg):
        try:
            d = loads(msg.payload)
        except Exception:
            return
        # 1) store (synchronous, one transaction per message)
        conn.execute(INSERT, (datetime.fromtimestamp(d.get("t", now_ns()) / 1e9, tz=timezone.utc),
                              d.get("r", ""), d.get("room"), d.get("sid"), d.get("k"),
                              float(d.get("v", 0)), int(d.get("seq", 0))))
        # 2) reactive rule
        if is_critical(d):
            client.publish(T_ACTUATOR.format(room=d["room"], aid="alarm"),
                           dumps({"eid": d.get("eid"), "act": "ALARM_ON", "t": d.get("t"),
                                  "t_dec": now_ns(), "agent": a.agent_id}), qos=0)
        # 3) deliberation and analytics, in the same thread
        if time.monotonic() - state["last_delib"] >= a.period:
            state["last_delib"] = time.monotonic()
            for dec in deliberate(conn):
                dec.update({"agent": a.agent_id, "t": now_ns()})
                client.publish(T_DECISION.format(room=dec["room"], agent=a.agent_id),
                               dumps(dec), qos=0)

    c = make_client(f"{a.agent_id}-{now_ns()}", a.host, a.port)
    c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe([(T_TELEMETRY_ALL, 0), (T_ALERT_ALL, 0)])
    c.on_message = on_msg
    stop = threading.Event()
    threading.Thread(target=heartbeat_loop, args=(c, a.agent_id, stop), daemon=True).start()
    try:
        c.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()


if __name__ == "__main__":
    main()
