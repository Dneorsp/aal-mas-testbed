"""Decoupled agents of the layered (hybrid) architecture. Each agent knows only the bus.

  reactive      (edge)  perceives telemetry, applies the critical rule, acts locally
  ingest        (core)  stores telemetry in the time-series store in batches (the
                        storage layer; agents never write SQL themselves)
  deliberative  (core)  builds beliefs from stored history and publishes comfort
                        decisions (BDI-style cycle: beliefs -> desire -> intention)
  interface     (core)  turns decisions/alerts into notifications for the caregiver

usage: python -m tb.agents <role> --port P [--agent-id ID]
"""
import argparse
import threading
import time
from datetime import datetime, timezone

import psycopg

from tb.common import (PG_DSN, SCHEMA, T_ACTUATOR, T_ALERT_ALL, T_DECISION, T_DECISION_ALL,
                       T_TELEMETRY_ALL, dumps, heartbeat_loop, is_critical, loads,
                       make_client, now_ns)


T_ROLE = "aal/sys/role/{role}"


def run_reactive(c, agent_id, stop, ha=False, claim_timeout=0.6):
    """Reactive agent. With ha=True several instances share the role: only the holder of the
    role acts; a standby takes the role over when the holder stops announcing it
    (task reassignment by role takeover)."""
    state = {"active": not ha, "holder": None, "last_claim": 0.0, "since": time.monotonic()}
    role_topic = T_ROLE.format(role="reactive")

    def on_msg(client, userdata, msg):
        if msg.topic == role_topic:
            try:
                holder = loads(msg.payload)["agent"]
            except Exception:
                return
            if holder != agent_id:
                state["holder"], state["last_claim"] = holder, time.monotonic()
                if state["active"] and holder < agent_id:  # deterministic tie-break
                    state["active"] = False
            return
        if not state["active"]:
            return
        try:
            d = loads(msg.payload)
        except Exception:
            return
        if is_critical(d):
            client.publish(T_ACTUATOR.format(room=d["room"], aid="alarm"),
                           dumps({"eid": d.get("eid"), "act": "ALARM_ON", "t": d.get("t"),
                                  "t_dec": now_ns(), "agent": agent_id}), qos=0)

    c.on_message = on_msg
    while not stop.is_set():
        if ha:
            now = time.monotonic()
            if not state["active"] and now - state["since"] > claim_timeout \
                    and now - state["last_claim"] > claim_timeout:
                state["active"] = True
                c.publish(f"aal/sys/takeover/{agent_id}", dumps({"agent": agent_id, "t": now_ns()}))
            if state["active"]:
                c.publish(role_topic, dumps({"agent": agent_id, "t": now_ns()}), qos=0)
        stop.wait(0.2)


def run_ingest(c, agent_id, stop, batch_ms=200):
    buf, lock = [], threading.Lock()

    def on_msg(client, userdata, msg):
        try:
            d = loads(msg.payload)
        except Exception:
            return
        with lock:
            buf.append((d.get("t", now_ns()) / 1e9, d.get("r", ""), d.get("room"), d.get("sid"),
                        d.get("k"), float(d.get("v", 0)), int(d.get("seq", 0))))

    c.on_message = on_msg
    with psycopg.connect(PG_DSN, autocommit=True) as conn:
        conn.execute(SCHEMA)
        while not stop.is_set():
            stop.wait(batch_ms / 1000)
            with lock:
                rows, buf[:] = list(buf), []
            if rows:
                with conn.cursor() as cur:
                    with cur.copy("COPY telemetry (ts, run_id, room, sid, kind, value, seq) "
                                  "FROM STDIN") as cp:
                        for r in rows:
                            cp.write_row((datetime.fromtimestamp(r[0], tz=timezone.utc),) + r[1:])


DELIBERATION_SQL = """
SELECT room, avg(value) AS mean_temp, count(*) AS n
FROM telemetry
WHERE kind = 'temp' AND ts > now() - interval '60 seconds'
GROUP BY room
"""
ANALYTIC_SQL = """
SELECT room, kind, percentile_cont(0.95) WITHIN GROUP (ORDER BY value) AS p95, count(*)
FROM telemetry
WHERE ts > now() - interval '5 minutes'
GROUP BY room, kind
"""
COMFORT_SETPOINT = 23.0  # desire: keep thermal comfort around the set point


def deliberate(conn):
    """One BDI-style cycle. Beliefs: recent history. Desire: comfort set point.
    Intention: adjust the set point of rooms that drift more than 1.5 C."""
    decisions = []
    for room, mean_temp, n in conn.execute(DELIBERATION_SQL).fetchall():
        if mean_temp is None:
            continue
        if abs(mean_temp - COMFORT_SETPOINT) > 1.5:
            decisions.append({"room": room, "k": "hvac_setpoint", "v": COMFORT_SETPOINT})
    conn.execute(ANALYTIC_SQL).fetchall()  # long-term analytics (trend detection)
    return decisions


def run_deliberative(c, agent_id, stop, period=2.0):
    with psycopg.connect(PG_DSN, autocommit=True) as conn:
        conn.execute(SCHEMA)
        while not stop.is_set():
            for d in deliberate(conn):
                d.update({"agent": agent_id, "t": now_ns()})
                c.publish(T_DECISION.format(room=d["room"], agent=agent_id), dumps(d), qos=0)
            stop.wait(period)


def run_interface(c, agent_id, stop):
    notified = [0]

    def on_msg(client, userdata, msg):
        notified[0] += 1  # a real deployment would notify the caregiver here

    c.on_message = on_msg
    stop.wait()


SUBSCRIPTIONS = {"reactive": [T_ALERT_ALL],                      # fast path: critical events only
                 "ingest": [T_TELEMETRY_ALL, T_ALERT_ALL],      # slow path: everything is stored
                 "interface": [T_DECISION_ALL]}
ROLES = {"reactive": run_reactive, "ingest": run_ingest,
         "deliberative": run_deliberative, "interface": run_interface}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=ROLES)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--agent-id", default=None)
    p.add_argument("--ha", action="store_true", help="reactive role shared with standby instances")
    a = p.parse_args()
    agent_id = a.agent_id or a.role
    stop = threading.Event()
    c = make_client(f"{agent_id}-{now_ns()}", a.host, a.port)
    topics = SUBSCRIPTIONS.get(a.role)
    if topics:  # subscribe on every (re)connection; set before the network loop starts
        subs = [(t, 0) for t in topics] + ([(T_ROLE.format(role="reactive"), 0)] if a.ha else [])
        c.on_connect = lambda cl, u, f, rc, pr: cl.subscribe(subs)
    c.loop_start()
    threading.Thread(target=heartbeat_loop, args=(c, agent_id, stop), daemon=True).start()
    try:
        if a.role == "reactive":
            run_reactive(c, agent_id, stop, ha=a.ha)
        else:
            ROLES[a.role](c, agent_id, stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        c.loop_stop()


if __name__ == "__main__":
    main()
