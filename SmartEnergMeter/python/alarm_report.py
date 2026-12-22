"""Read-only alarm audit derived from actual O52 SQLite records.

NOTE: A 3-LED state is a *load policy* warning, not proof of overcurrent.
The dashboard thresholds define warning classifications only: they do not change
ESP32 firmware's independent local current/voltage fault decisions.
"""
from __future__ import annotations

import math
import pandas as pd

COLUMNS = ["received_utc", "level", "alarm", "source", "detail", "led_count", "led_current_ma", "motor_current_ma", "motor_voltage_v"]


def _num(value, default=None):
    try:
        f = float(value)
        return f if math.isfinite(f) else default
    except (ValueError, TypeError):
        return default


def make_alarm_evaluation(tables: dict[str, pd.DataFrame],
                          current_threshold_ma: float = 450.0,
                          voltage_threshold_v: float = 4.5) -> pd.DataFrame:
    """One warning per crossing / real ESP32 event, not one per polling sample.

    Timestamps are original host-received UTC values; UI handles local display.
    """
    alarms: list[dict] = []

    def add(ts, level, alarm, source, detail, led_count=None, led_current=None,
            motor_current=None, motor_voltage=None):
        alarms.append(dict(zip(COLUMNS, (
            ts, level, alarm, source, detail, led_count,
            led_current, motor_current, motor_voltage))))

    samples = tables.get("snapshots", pd.DataFrame())
    if not samples.empty:
        samples = samples.sort_values(["received_utc", "id"] if "id" in samples else ["received_utc"])
        prev_boot = None
        prev_flags = (False, False, False)
        for row in samples.to_dict("records"):
            boot = row.get("boot_id")
            if boot != prev_boot:
                prev_flags = (False, False, False)
            prev_boot = boot
            count = int(_num(row.get("led_count"), 0))
            running = bool(row.get("motor_running"))
            current = _num(row.get("motor_current_ma"))
            voltage = _num(row.get("motor_voltage_v"))
            lcurrent = _num(row.get("led_current_ma"))
            flags = (
                count == 3,
                running and current is not None and current > current_threshold_ma,
                running and voltage is not None and voltage < voltage_threshold_v,
            )
            if flags[0] and not prev_flags[0]:
                add(row["received_utc"], "WARNING", "HIGH_LED_LOAD_3", "INA219 /data",
                    f"YÜKSEK LED YÜKÜ: 3 LED aktif. Ölçülen LED akımı {lcurrent if lcurrent is not None else 'N/A'} mA; LED sayısı tek başına gerçek aşırı akımı kanıtlamaz.",
                    count, lcurrent, current, voltage)
            if flags[1] and not prev_flags[1]:
                add(row["received_utc"], "WARNING", "HIGH_MOTOR_CURRENT", "INA219 /data",
                    f"Motor akımı {current:.2f} mA > arayüz uyarı eşiği {current_threshold_ma:.2f} mA.",
                    count, lcurrent, current, voltage)
            if flags[2] and not prev_flags[2]:
                add(row["received_utc"], "WARNING", "LOW_MOTOR_VOLTAGE", "INA219 /data",
                    f"Motor beslemesi {voltage:.3f} V < arayüz uyarı eşiği {voltage_threshold_v:.3f} V.",
                    count, lcurrent, current, voltage)
            prev_flags = flags

    event_map = {
        "FAULT_LED_LOAD_LIMIT": ("CRITICAL", "FOUR_LED_SHUTDOWN",
                                 "4 LED talebi: ESP32 koruma kilidi etkin; yükler kapatıldı. İşleme devam etmek için yetkili RFID kartını okutun."),
        "FAULT_LED_POLICY_LIMIT": ("CRITICAL", "FOUR_LED_SHUTDOWN",
                                   "4 LED politikası: ESP32 yükleri kapattı; yetkili RFID kartıyla kilidi açın."),
        "BUTTON_BLOCKED": ("ERROR", "RFID_REQUIRED_LED_BLOCKED",
                           "Koruma kilidindeyken LED butonuna basıldı. LED çalıştırılamaz; önce yetkili RFID kartını okutun."),
        "FAULT_MOTOR_OVERCURRENT": ("CRITICAL", "MOTOR_OVERCURRENT_SHUTDOWN",
                                    "ESP32 motor aşırı akım korumasıyla durdurdu; yetkili RFID ile sıfırlama gerekli."),
        "FAULT_MOTOR_UNDERVOLTAGE": ("CRITICAL", "MOTOR_UNDERVOLTAGE_SHUTDOWN",
                                     "ESP32 motor düşük voltaj korumasıyla durdurdu; yetkili RFID ile sıfırlama gerekli."),
        "RFID_ACCESS_DENIED": ("WARNING", "RFID_ACCESS_DENIED",
                               "Yetkisiz RFID kartı reddedildi; koruma kilidi açılmadı."),
        "RFID_RESET_DENIED_UNSAFE": ("WARNING", "RFID_RESET_DENIED_UNSAFE",
                                      "Yetkili RFID okutuldu fakat güvenli reset koşulları sağlanmadı."),
    }
    ev = tables.get("events", pd.DataFrame())
    if not ev.empty:
        for row in ev.to_dict("records"):
            code = str(row.get("code", "")).upper()
            if code not in event_map:
                continue
            level, alarm, detail = event_map[code]
            add(row["received_utc"], level, alarm, f"ESP32 event {code}", detail,
                4 if alarm == "FOUR_LED_SHUTDOWN" else None,
                _num(row.get("led_current_ma")), _num(row.get("motor_current_ma")),
                _num(row.get("motor_voltage_v")))

    cmds = tables.get("http_motor_commands", pd.DataFrame())
    if not cmds.empty:
        for row in cmds.to_dict("records"):
            if str(row.get("action", "")).lower() != "start":
                continue
            if str(row.get("outcome", "")).upper() not in ("REJECTED", "DENIED", "FAILED"):
                continue
            detail = str(row.get("details", ""))
            if "FAULT_LOCKED" in detail.upper():
                add(row["created_utc"], "ERROR", "RFID_REQUIRED_MOTOR_BLOCKED", "HTTP /motor",
                    "Koruma kilidinde motor başlatma reddedildi. Motor çalıştırılamaz; yetkili RFID kartını okutun.")

    if not alarms:
        return pd.DataFrame(columns=COLUMNS)
    result = pd.DataFrame(alarms, columns=COLUMNS)
    # Match host UTC timestamps (event arrival and sampled data can differ).
    result["_dt"] = pd.to_datetime(result["received_utc"], errors="coerce", utc=True)
    return result.sort_values("_dt", kind="stable").drop(columns="_dt").reset_index(drop=True)


def format_local_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Replace ISO UTC timestamps with Turkish wall clock; preserve numeric types."""
    result = frame.copy()
    for name in ("received_utc", "created_utc", "recorded_utc", "started_utc", "ended_utc"):
        if name in result.columns:
            dt = pd.to_datetime(result[name], utc=True, errors="coerce")
            display = dt.dt.tz_convert("Europe/Istanbul").dt.strftime("%d.%m.%Y %H:%M:%S")
            result[name] = display.where(dt.notna(), "")
    return result


def format_csv(frame: pd.DataFrame) -> bytes:
    """Single Excel-friendly CSV, consistent float precision without duplicating tables."""
    return format_local_table(frame).to_csv(index=False, float_format="%.6f", encoding="utf-8-sig").encode("utf-8-sig")
