"""MQTT 5 클라이언트 생성. 프로세스별 고정 Client ID, Session Expiry, 수동 ACK (설계서 4.2)."""
from __future__ import annotations

import paho.mqtt.client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties

from pilot.config import section


def make_client(client_id: str, manual_ack: bool = False) -> mqtt.Client:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv5,
        manual_ack=manual_ack,
    )
    client.max_inflight_messages_set(20)
    client.reconnect_delay_set(1, 30)
    return client


def connect(client: mqtt.Client, clean_start: bool = False) -> None:
    """영속 세션으로 접속 (clean_start=False + Session Expiry)."""
    cfg = section("mqtt")
    props = Properties(PacketTypes.CONNECT)
    props.SessionExpiryInterval = cfg["session_expiry_s"]
    client.connect(cfg["host"], cfg["port"], keepalive=cfg["keepalive_s"],
                   clean_start=clean_start, properties=props)
