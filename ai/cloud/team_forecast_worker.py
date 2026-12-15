"""Forecast adapter for common/include/aq_topics.h. No broker used in replay."""
import argparse
import json
import os
import time
from pathlib import Path

from team_contract import (
    FORECAST_TOPIC, SENSOR_TOPIC, STATUS_TOPIC, MinuteBuffer,
    forecast_payload, normalize_minute,
)


def consume(payload, runtime, history, zone):
    record = normalize_minute(payload)
    if not history.push(record):
        return None
    result = runtime.predict(list(history.records), tz=zone)
    return forecast_payload(result) if result is not None else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--broker', default='localhost')
    parser.add_argument('--port', type=int, default=1883)
    parser.add_argument('--timezone', default='Asia/Ho_Chi_Minh')
    parser.add_argument('--username')
    parser.add_argument('--tls-ca')
    parser.add_argument('--offline-replay', type=Path)
    args = parser.parse_args()
    from forecast_worker import ForecastRuntime
    runtime, history = ForecastRuntime(), MinuteBuffer()
    if args.offline_replay:
        result = None
        for line in args.offline_replay.read_text(encoding='utf-8').splitlines():
            if line.strip():
                result = consume(line, runtime, history, args.timezone)
        if result is None:
            raise SystemExit('Replay requires at least 80 consecutive valid minutes')
        result.update(replay=True, published=False, source='recorded DALTON fixture')
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return
    import paho.mqtt.client as mqtt
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='aq-ai-forecast')
    client.will_set(STATUS_TOPIC, 'offline', qos=1, retain=True)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    if args.username:
        password = os.environ.get('AQ_MQTT_PASSWORD')
        if password is None:
            parser.error('Set AQ_MQTT_PASSWORD when using --username')
        client.username_pw_set(args.username, password)
    if args.tls_ca:
        client.tls_set(ca_certs=args.tls_ca)

    def connected(c, userdata, flags, reason, properties):
        if reason != 0:
            return
        history.clear()
        c.subscribe(SENSOR_TOPIC, qos=1)
        c.publish(STATUS_TOPIC, 'online', qos=1, retain=True)

    def message(c, userdata, msg):
        if msg.retain:  # Minute input is explicitly non-retained in the contract.
            return
        try:
            record = normalize_minute(msg.payload)
            if not time.time()-180 <= record['ts'] <= time.time()+120:
                history.clear()
                return
            result = consume(msg.payload, runtime, history, args.timezone)
            if result is not None:
                c.publish(FORECAST_TOPIC, json.dumps(result, allow_nan=False), qos=1, retain=False)
        except (ValueError, KeyError, TypeError, OverflowError) as error:
            history.clear()
            print('Rejected minute:', type(error).__name__, flush=True)

    client.on_connect, client.on_message = connected, message
    client.connect(args.broker, args.port)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        client.publish(STATUS_TOPIC, 'offline', qos=1, retain=True).wait_for_publish(timeout=1)
        client.disconnect()


if __name__ == '__main__':
    main()
