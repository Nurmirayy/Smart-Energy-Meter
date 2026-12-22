"""Direct, short-lived HTTP control for unmodified O52 ESP32-S3 firmware.

No MQTT, no pre-command GET, no automatic START retry. STOP is idempotent,
but ambiguous outcomes still require verification. Timings represent round-trip
HTTP acknowledgement, not mechanical standstill.
"""
from __future__ import annotations
import time
import requests

class MotorHTTPError(RuntimeError):
    pass


def _session() -> requests.Session:
    s = requests.Session()
    # Direct LAN access; avoid slow environment proxies where configured.
    s.trust_env = False
    return s


def send_motor_fast(config: dict, action: str, pwm: int = 120,
                    duration_s: int = 3, connect_timeout: float = 0.35,
                    read_timeout: float = 1.25) -> dict:
    action = action.lower().strip()
    if action not in ('start', 'stop'):
        raise ValueError('action must be start or stop')
    if action == 'start' and (not 120 <= int(pwm) <= 180 or not 3 <= int(duration_s) <= 20):
        raise ValueError('START requires PWM 120..180 and duration 3..20 seconds')
    api_key = str(config.get('api_key',''))
    if len(api_key) < 16:
        raise ValueError('API key must have at least 16 characters')
    url = str(config['esp32_url']).rstrip('/') + '/motor'
    data = {'action': action}
    if action == 'start':
        data.update(pwm=str(int(pwm)), duration_s=str(int(duration_s)))
    started = time.perf_counter()
    with _session() as client:
        try:
            resp = client.post(url, data=data, headers={'X-API-Key': api_key},
                               timeout=(connect_timeout, read_timeout))
        except requests.Timeout as exc:
            ms = (time.perf_counter()-started)*1000
            raise MotorHTTPError(f'HTTP timeout after {ms:.0f} ms; {action.upper()} state UNKNOWN. '
                                 'Do not retry START blindly; inspect motor and /data.') from exc
        except requests.RequestException as exc:
            raise MotorHTTPError(f'ESP32 LAN command failed: {exc}') from exc
        elapsed_ms = (time.perf_counter()-started)*1000
        try:
            payload=resp.json()
        except ValueError:
            payload={'message':resp.text[:250]}
        if not resp.ok:
            raise MotorHTTPError(f'ESP32 rejected {action.upper()} ({resp.status_code}): {payload}')
        if not isinstance(payload,dict):
            raise MotorHTTPError(f'Unexpected device response: {payload!r}')
        return {'action':action,'elapsed_ms':round(elapsed_ms,2),'response':payload,
                'http_status':resp.status_code}


def probe_motor_http(config: dict, connect_timeout: float = 0.35,
                     read_timeout: float = 0.8) -> dict:
    with _session() as client:
        resp=client.get(str(config['esp32_url']).rstrip('/')+'/data',
                        timeout=(connect_timeout,read_timeout))
        resp.raise_for_status()
        return resp.json()
