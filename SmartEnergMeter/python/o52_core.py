"""O52 IoT acquisition/database core. Standard-library DB and config; requests for HTTP.

No arbitrary LED control or remote fault reset; ESP32 makes local safety decisions.
"""
from __future__ import annotations
import json
import os
import ipaddress
import re
import tempfile
from urllib.parse import urlsplit
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import requests

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("o52")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def settings_path() -> Path:
    return ROOT / "config" / "config.json"


def ensure_settings_file(path: Path | None = None) -> Path:
    """Create local settings on first run; never overwrite user edits."""
    file = Path(path) if path else settings_path()
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        template = ROOT / "config" / "config.example.json"
        file.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    return file


def normalize_address(value: str) -> str:
    """Accept LAN IP, host:port or http://host:port; reject paths and bad ports."""
    value = str(value).strip()
    if not value:
        raise ValueError("IP adresi boş olamaz")
    if not value.lower().startswith(("http://", "https://")):
        value = "http://" + value
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("IP/adres geçersiz")
    if parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("Yalnızca IP/host ve isteğe bağlı port gir; /data yazma")
    host = parsed.hostname
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise ValueError("IP veya ana bilgisayar adı hatalı")
    # Numeric dotted host must be a real IPv4 (not a malformed IP).
    if re.fullmatch(r"[0-9.]+", host):
        try: ipaddress.IPv4Address(host)
        except ValueError as exc: raise ValueError("Geçerli IPv4 adresi gir") from exc
    try: port = parsed.port
    except ValueError as exc: raise ValueError("Port 1–65535 arasında olmalı") from exc
    return f"{parsed.scheme}://{host}{(':' + str(port)) if port is not None else ''}"


def load_config(path: Path | None = None) -> dict:
    file = ensure_settings_file(path)
    c = json.loads(file.read_text(encoding="utf-8"))
    c["esp32_url"] = normalize_address(c.get("esp32_url", ""))
    c["api_key"] = str(c.get("api_key", ""))
    c["poll_seconds"] = max(0.15, float(c.get("poll_seconds", 0.35)))
    c["request_timeout_seconds"] = max(0.2, float(c.get("request_timeout_seconds", 2)))
    db_path = Path(c.get("database_path", "data/o52_final.db"))
    c["database_path"] = db_path if db_path.is_absolute() else ROOT / db_path
    return c


def save_connection(esp32_url: str, api_key: str | None = None) -> dict:
    """Persist IP for Streamlit and collector; preserve all other settings."""
    file = ensure_settings_file()
    address = normalize_address(esp32_url)
    old = json.loads(file.read_text(encoding="utf-8"))
    old["esp32_url"] = address
    if api_key is not None:
        old["api_key"] = str(api_key)
    # Atomic replace avoids a collector reading half-written JSON.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(file.parent),
                                     prefix=".o52_", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        json.dump(old, f, indent=2, ensure_ascii=False)
        f.write("\n")
    try: os.replace(tmp, file)
    finally: tmp.unlink(missing_ok=True)
    return load_config()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(db_path), timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=10000")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db(c: sqlite3.Connection) -> None:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS snapshots (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      received_utc TEXT NOT NULL,
      boot_id INTEGER NOT NULL,
      uptime_ms INTEGER NOT NULL,
      event_seq INTEGER NOT NULL,
      led_voltage_v REAL, led_current_ma REAL, led_power_w REAL, led_energy_wh REAL,
      motor_voltage_v REAL, motor_current_ma REAL, motor_power_w REAL, motor_energy_wh REAL,
      total_power_w REAL, total_energy_wh REAL,
      led_count INTEGER, led_group1 INTEGER, led_group2 INTEGER, led_group3 INTEGER,
      motor_running INTEGER, motor_pwm INTEGER,
      fault_locked INTEGER, fault_reason TEXT, wifi_rssi_dbm INTEGER,
      led_valid INTEGER, motor_valid INTEGER,
      UNIQUE(boot_id, uptime_ms)
    );
    CREATE INDEX IF NOT EXISTS idx_snapshots_utc ON snapshots(received_utc);
    CREATE TABLE IF NOT EXISTS events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      received_utc TEXT NOT NULL,
      boot_id INTEGER NOT NULL,
      seq INTEGER NOT NULL,
      uptime_ms INTEGER NOT NULL,
      code TEXT NOT NULL,
      led_current_ma REAL,
      motor_current_ma REAL,
      motor_voltage_v REAL,
      software_shutdown_us INTEGER,
      UNIQUE(boot_id,seq)
    );
    CREATE INDEX IF NOT EXISTS idx_events_utc ON events(received_utc);
    CREATE TABLE IF NOT EXISTS collector_log (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      received_utc TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS experiment_sessions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL, scenario TEXT NOT NULL,
      started_utc TEXT NOT NULL, ended_utc TEXT,
      notes TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS ground_truth (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      session_id INTEGER REFERENCES experiment_sessions(id),
      recorded_utc TEXT NOT NULL,
      condition TEXT NOT NULL,
      expected_alarm INTEGER NOT NULL CHECK(expected_alarm IN (0,1)),
      observed_alarm INTEGER NOT NULL CHECK(observed_alarm IN (0,1)),
      comment TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS reference_readings (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      session_id INTEGER REFERENCES experiment_sessions(id),
      recorded_utc TEXT NOT NULL, channel TEXT NOT NULL CHECK(channel IN ('LED','Motor')),
      metric TEXT NOT NULL CHECK(metric IN ('voltage_v','current_ma')),
      ina219_value REAL NOT NULL, reference_value REAL NOT NULL,
      note TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS device_cursor (
      id INTEGER PRIMARY KEY CHECK(id=1), boot_id INTEGER NOT NULL, event_seq INTEGER NOT NULL
    );
    """)
    c.commit()


def save_snapshot(c: sqlite3.Connection, data: dict, timestamp: str | None = None) -> bool:
    if data.get("schema_version") != 1:
        raise ValueError("Unsupported /data schema_version")
    from ip_finder import valid_o52_packet
    if not valid_o52_packet(data): raise ValueError("Not a valid O52 device response")
    led, motor = data["led"], data["motor"]
    groups = data["led_groups"]
    if len(groups) != 3:
        raise ValueError("Malformed LED group list")
    vals = (
        timestamp or utcnow(), int(data["boot_id"]), int(data["uptime_ms"]),
        int(data["event_seq"]),
        led["voltage_v"], led["current_ma"], led["power_w"], led["energy_wh"],
        motor["voltage_v"], motor["current_ma"], motor["power_w"], motor["energy_wh"],
        data["total_load_power_w"], data["total_load_energy_wh"],
        int(data["led_count"]), *map(int, groups),
        int(data["motor_running"]), int(data["pwm"]),
        int(data["fault_locked"]), data["fault_reason"], data.get("wifi_rssi_dbm"),
        int(led["valid"]), int(motor["valid"])
    )
    cur = c.execute("""INSERT OR IGNORE INTO snapshots
    (received_utc,boot_id,uptime_ms,event_seq,
     led_voltage_v,led_current_ma,led_power_w,led_energy_wh,
     motor_voltage_v,motor_current_ma,motor_power_w,motor_energy_wh,
     total_power_w,total_energy_wh,led_count,led_group1,led_group2,led_group3,
     motor_running,motor_pwm,fault_locked,fault_reason,wifi_rssi_dbm,led_valid,motor_valid)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vals)
    return cur.rowcount == 1


def save_events(c: sqlite3.Connection, body: dict, timestamp: str | None = None) -> int:
    stamp = timestamp or utcnow()
    count = 0
    for e in body["events"]:
        cur = c.execute("""INSERT OR IGNORE INTO events
        (received_utc,boot_id,seq,uptime_ms,code,led_current_ma,motor_current_ma,motor_voltage_v,software_shutdown_us)
        VALUES (?,?,?,?,?,?,?,?,?)""", (
            stamp, int(body["boot_id"]), int(e["seq"]), int(e["uptime_ms"]),
            str(e["code"]), e.get("led_current_ma"),e.get("motor_current_ma"),e.get("motor_voltage_v"),e.get("software_shutdown_us")
        ))
        count += cur.rowcount
    return count


def log_issue(c: sqlite3.Connection, kind: str, message: str) -> None:
    c.execute("INSERT INTO collector_log(received_utc,kind,message) VALUES (?,?,?)",(utcnow(),kind,message[:1000]))


def get_cursor(c: sqlite3.Connection) -> tuple[int,int] | None:
    row=c.execute("SELECT boot_id,event_seq FROM device_cursor WHERE id=1").fetchone()
    return (int(row[0]),int(row[1])) if row else None


def set_cursor(c: sqlite3.Connection, boot: int, seq: int) -> None:
    c.execute("""INSERT INTO device_cursor(id,boot_id,event_seq) VALUES (1,?,?)
    ON CONFLICT(id) DO UPDATE SET boot_id=excluded.boot_id,event_seq=excluded.event_seq""",(boot,seq))


def create_motor_log(db: sqlite3.Connection) -> None:
    """Create command history once. Separate from the legacy serial motor_commands table."""
    db.execute("""CREATE TABLE IF NOT EXISTS http_motor_commands (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_utc TEXT NOT NULL,
        action TEXT NOT NULL,
        duration_s INTEGER,
        requested_pwm INTEGER,
        outcome TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""")
    db.commit()

def record_motor_http(db: sqlite3.Connection, action: str, duration: int | None,
                      pwm: int | None, outcome: str, details: str = '') -> None:
    create_motor_log(db)
    db.execute("""INSERT INTO http_motor_commands
    (created_utc,action,duration_s,requested_pwm,outcome,details) VALUES (?,?,?,?,?,?)""",
    (utcnow(),action,duration,pwm,outcome,details[:500]))
    db.commit()

class DeviceAPI:
    def __init__(self, config: dict):
        self.root=config["esp32_url"]
        self.timeout=config["request_timeout_seconds"]
        self.key=config["api_key"]
        self.session=requests.Session()

    def data(self) -> dict:
        r=self.session.get(self.root+"/data",timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def capabilities(self) -> dict:
        r=self.session.get(self.root+"/capabilities",timeout=self.timeout)
        r.raise_for_status()
        data=r.json()
        if data.get("project")!="O52_HTTP_FINAL" or not data.get("http_motor"):
            raise ValueError("This ESP32 does not run O52 HTTP motor firmware")
        return data

    def verify_motor_key(self) -> bool:
        if len(str(self.key))<16:raise ValueError("API key is missing or too short")
        response=self.session.get(self.root+"/auth",headers={"X-API-Key":self.key},timeout=self.timeout)
        if response.status_code==403:raise ValueError("Wrong HTTP motor API key")
        response.raise_for_status()
        if not response.json().get("ok"):raise ValueError("Auth response was invalid")
        return True

    def events(self, after: int) -> dict:
        r=self.session.get(self.root+"/events",params={"after":after},timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def motor_command(self, action: str, pwm: int = 120, duration_s: int = 3) -> dict:
        if action not in ("start", "stop"):
            raise ValueError("Invalid action")
        if action=="start" and not (120<=pwm<=180 and 3<=duration_s<=20):
            raise ValueError("PWM 120..180 and duration 3..20 s required")
        if len(str(self.key))<16:
            raise ValueError("Configure an API key at least 16 chars long")
        payload={"action":action}
        if action=="start":payload.update(pwm=str(pwm),duration_s=str(duration_s))
        r=self.session.post(self.root+"/motor",data=payload,
                            headers={"X-API-Key":self.key},timeout=self.timeout)
        try:body=r.json()
        except ValueError:body={"message":r.text[:300]}
        if not r.ok:
            raise RuntimeError(f"ESP32 HTTP {r.status_code}: {body}")
        return body


def collect_once(api: DeviceAPI, db: sqlite3.Connection) -> dict[str, Any]:
    """Idempotent event and snapshot ingestion across GUI reloads and process restarts."""
    snapshot=api.data()
    boot=int(snapshot["boot_id"])
    saved=get_cursor(db)
    # Device reboot => old cursor no longer valid. The physical boot id is distinct.
    if saved is None or saved[0]!=boot:
        after=0
        if saved is not None:log_issue(db,"REBOOT",f"Device boot {saved[0]} -> {boot}")
    else:
        after=saved[1]
    # The firmware returns at most 16 ordered events per response.
    count=0
    had_gap=False
    seq_after=after
    target=int(snapshot.get("event_seq",0))
    for page in range(10):
        ev=api.events(seq_after)
        if int(ev["boot_id"])!=boot:
            raise RuntimeError("ESP32 reboot during data/events collection")
        if ev.get("gap"):
            had_gap=True
            if page==0:
                log_issue(db,"EVENT_GAP",f"boot={boot}, requested after={seq_after}; oldest={ev.get('oldest_seq')}")
        items=ev.get("events",[])
        if not items:break
        count+=save_events(db,ev)
        new_after=max(int(x["seq"]) for x in items)
        if new_after<=seq_after:break
        seq_after=new_after
        if seq_after>=target:break
    set_cursor(db,boot,seq_after)
    save_snapshot(db,snapshot)
    db.commit()
    return {"snapshot":snapshot,"events_new":count,"event_gap":had_gap}
