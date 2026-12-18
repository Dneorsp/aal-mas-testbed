"""Common definitions for the testbed: topics, message format, MQTT and DB helpers.

Message contract (JSON over MQTT):
  telemetry  aal/<room>/sensor/<sid>          {"sid","room","k","v","seq","t","r"}
  alert      aal/<room>/alert/<sid>           {"sid","room","k","v","seq","t","r","eid","crit"}
  actuator   aal/<room>/actuator/<aid>        {"eid","act","t","t_dec","agent"}
  decision   aal/<room>/agent/<agent>/decision {"agent","room","k","v","t"}
  heartbeat  aal/sys/hb/<agent>               {"agent","t"}
"""
import json
import os
import time

import paho.mqtt.client as mqtt

T_TELEMETRY = "aal/{room}/sensor/{sid}"
T_TELEMETRY_ALL = "aal/+/sensor/#"
T_ALERT = "aal/{room}/alert/{sid}"          # critical-event channel (fall, panic button)
T_ALERT_ALL = "aal/+/alert/#"
T_ACTUATOR = "aal/{room}/actuator/{aid}"
T_ACTUATOR_ALL = "aal/+/actuator/#"
T_DECISION = "aal/{room}/agent/{agent}/decision"
T_DECISION_ALL = "aal/+/agent/#"
T_HEARTBEAT = "aal/sys/hb/{agent}"
T_HEARTBEAT_ALL = "aal/sys/hb/#"

PG_DSN = os.environ.get("TB_PG_DSN", "host=127.0.0.1 dbname=tb user=tb password=tb")

FALL_THRESHOLD = 0.5  # critical rule: fall flag above threshold triggers the alarm


def now_ns() -> int:
    return time.time_ns()


def dumps(obj) -> bytes:
    return json.dumps(obj, separators=(",", ":")).encode()


def loads(payload: bytes):
    return json.loads(payload)


def make_client(client_id: str, host: str, port: int, keepalive: int = 5,
                clean: bool = True) -> mqtt.Client:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                    clean_session=clean)
    c.max_queued_messages_set(0)
    c.reconnect_delay_set(min_delay=1, max_delay=2)
    c.connect_async(host, port, keepalive)
    return c


def is_critical(msg: dict) -> bool:
    """Reactive rule shared by every deployment (same logic, different placement)."""
    return msg.get("k") == "fall" and float(msg.get("v", 0)) > FALL_THRESHOLD


def heartbeat_loop(client: mqtt.Client, agent: str, stop, period: float = 0.2):
    topic = T_HEARTBEAT.format(agent=agent)
    while not stop.is_set():
        client.publish(topic, dumps({"agent": agent, "t": now_ns()}), qos=0)
        stop.wait(period)


SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry (
    ts      timestamptz NOT NULL,
    run_id  text        NOT NULL,
    room    text,
    sid     text,
    kind    text,
    value   double precision,
    seq     bigint
);
CREATE INDEX IF NOT EXISTS telemetry_run_ts ON telemetry (run_id, ts);
CREATE INDEX IF NOT EXISTS telemetry_ts ON telemetry (ts);
"""
