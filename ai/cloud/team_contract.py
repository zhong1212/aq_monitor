"""Adapt the team's ISO/flags MQTT contract to the frozen AI runtime."""
import json
import math
from collections import deque
from datetime import datetime, timedelta, timezone

SENSOR_TOPIC = 'aq/sensor/minute'
FORECAST_TOPIC = 'aq/forecast'
STATUS_TOPIC = 'aq/sys/ai_service'
METRICS = ('pm1', 'pm25', 'pm10', 'co2', 'temp', 'rh')
VIETNAM = timezone(timedelta(hours=7))


def normalize_minute(payload):
    record = json.loads(payload) if isinstance(payload, (str, bytes)) else payload
    if not isinstance(record, dict) or not isinstance(record.get('ts'), str):
        raise ValueError('Expected an object with an ISO timestamp')
    stamp = datetime.fromisoformat(record['ts'].replace('Z', '+00:00'))
    if stamp.utcoffset() is None:
        raise ValueError('Timestamp requires a timezone')
    flags = record.get('flags', {})
    if not isinstance(flags, dict) or flags.get('pms_ok') is not True or flags.get('scd_ok') is not True:
        raise ValueError('Sensor quality flags are not valid')
    out = {'ts': int(stamp.timestamp()), 'ok': {'pms': True, 'scd': True}}
    for name in METRICS:
        value = record.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('Missing or non-finite metric: ' + name)
        out[name] = float(value)
    if any(out[name] < 0 for name in ('pm1', 'pm25', 'pm10', 'co2')) or not 0 <= out['rh'] <= 100:
        raise ValueError('Metric outside the physical range')
    return out


class MinuteBuffer:
    """One source on the team's single-device topic; restart on missing minutes."""
    def __init__(self):
        self.records = deque(maxlen=80)

    def clear(self):
        self.records.clear()

    def push(self, record):
        if self.records:
            delta = record['ts'] - self.records[-1]['ts']
            if delta <= 0:
                return False
            if delta != 60:
                self.clear()
        self.records.append(record)
        return True


def forecast_payload(prediction):
    result = dict(prediction)
    for key in ('ts', 'generated_at', 'valid_until'):
        result[key] = datetime.fromtimestamp(prediction[key], VIETNAM).isoformat()
    if prediction.get('horizon_min') != [30, 60]:
        raise ValueError('Unexpected forecast horizons')
    for name in ('pm25', 'co2'):
        values = prediction[name]
        if len(values) != 2 or any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError('Invalid forecast values')
    # Point regression has no calibrated exceedance probability. The dashboard
    # already renders missing p_exceed as unavailable; never invent a number.
    result.pop('p_exceed', None)
    result['calibrated_p_exceed_available'] = False
    return result
