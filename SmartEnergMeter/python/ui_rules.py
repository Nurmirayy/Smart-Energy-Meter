"""UI-only thresholds and explanatory alerts: never actuate physical loads."""
from __future__ import annotations
import math

VISIBLE_WATT_THRESHOLD = 0.03700


def channel_display_power(value: float | None) -> float | None:
    """Return a chartable value only above 0.03700 W; do not alter raw storage."""
    if value is None:
        return None
    try:
        number=float(value)
    except (TypeError,ValueError):
        return None
    if not math.isfinite(number) or number <= VISIBLE_WATT_THRESHOLD:
        return None
    return number


def led_telemetry_alerts(packet: dict) -> list[tuple[str,str]]:
    """Distinguish 3 active LEDs from a 4-LED *request* already cut by firmware."""
    out=[]
    count=int(packet.get('led_count',0))
    reason=str(packet.get('fault_reason','')).upper()
    if packet.get('fault_locked') and reason in ('LED_LOAD_LIMIT','LED_POLICY_LIMIT'):
        out.append(('error','4 LED sınırı tetiklendi: yükler koruma politikasıyla durduruldu. Lütfen yetkili RFID kartını okutarak işleminize devam edin.'))
    elif count>=3:
        out.append(('warning','YÜKSEK LED YÜKÜ UYARISI — 3 LED aktif. Akımı ve besleme gerilimini kontrol edin.'))
    return out


def motor_telemetry_alerts(packet: dict,current_limit_ma: float=450.0,
                           voltage_limit_v: float=4.5) -> list[tuple[str,str]]:
    out=[]
    motor=packet.get('motor') or {}
    reason=str(packet.get('fault_reason','')).upper()
    locked=bool(packet.get('fault_locked'))
    if locked and reason in ('MOTOR_OVERCURRENT','MOTOR_UNDERVOLTAGE'):
        description=('AŞIRI AKIM' if reason=='MOTOR_OVERCURRENT' else 'DÜŞÜK GERİLİM')
        return [('error',f'MOTOR KORUMASI — {description} nedeniyle motor durduruldu. Lütfen sorunu giderin ve yetkili RFID kartını okutarak devam edin.')]
    if packet.get('motor_running'):
        try:
            current=float(motor.get('current_ma',0))
            voltage=float(motor.get('voltage_v',0))
        except (TypeError,ValueError):return out
        if math.isfinite(current) and current>=current_limit_ma:
            out.append(('warning',f'YÜKSEK MOTOR AKIMI — {current:.1f} mA (arayüz uyarı eşiği {current_limit_ma:.0f} mA).'))
        if math.isfinite(voltage) and voltage<voltage_limit_v:
            out.append(('warning',f'MOTOR GERİLİM DÜŞÜŞÜ — {voltage:.3f} V (arayüz uyarı eşiği {voltage_limit_v:.2f} V).'))
    return out
