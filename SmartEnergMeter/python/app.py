"""O52 Smart Energy Meter — dark English dashboard.

The overview is visually redesigned; existing device, experiment, audit and
validation workflows remain available below it. No hardware is required to
open the UI: live device polling is disabled by default.
"""
from __future__ import annotations

import time
from pathlib import Path
from ip_finder import find_devices, local_subnets, valid_o52_packet
from exports import read_tables, workbook_bytes, chart_png
from motor_calibration import speed_label
from http_motor_fast import send_motor_fast, probe_motor_http
from ui_rules import channel_display_power, led_telemetry_alerts, motor_telemetry_alerts
from datetime import datetime, timezone, date, timedelta, time as clock_time
from zoneinfo import ZoneInfo
from date_reports import read_date_range, utc_bounds
from alarm_report import make_alarm_evaluation, format_local_table, format_csv

import pandas as pd
import streamlit as st

from o52_core import (
    load_config,
    save_connection,
    save_snapshot,
    normalize_address,
    connect,
    init_db,
    DeviceAPI,
    create_motor_log,
    record_motor_http,
)

st.set_page_config(
    page_title="O52 | Energy Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Visual system
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');

    :root {
        --o52-bg: #0a101b;
        --o52-panel: #111b2a;
        --o52-panel-2: #152235;
        --o52-border: rgba(148, 163, 184, .15);
        --o52-text: #edf3fa;
        --o52-muted: #91a0b5;
        --o52-accent: #27d3b2;
        --o52-blue: #65a9ff;
        --o52-amber: #f4bd62;
        --o52-red: #ff737d;
    }

    html, body, [class*="css"] {
        font-family: 'Manrope', sans-serif;
    }
    .stApp {
        background:
          radial-gradient(ellipse at 78% 0%, rgba(39,211,178,.08), transparent 32%),
          var(--o52-bg);
        color: var(--o52-text);
    }
    /* Keep Streamlit's fixed toolbar visually separate from page content. */
    [data-testid="stHeader"] {
        background: #0a101b !important;
        border-bottom: 1px solid rgba(148, 163, 184, .10);
        backdrop-filter: none !important;
        z-index: 1000;
    }
    [data-testid="stSidebar"] {
        background: #0d1624;
        border-right: 1px solid var(--o52-border);
    }
    [data-testid="stSidebar"] > div { padding-top: 1.2rem; }
    .block-container {
        max-width: 1500px;
        /* Extra clearance below Streamlit's fixed top toolbar. */
        padding-top: 5.25rem;
        padding-bottom: 3rem;
    }
    h1, h2, h3, h4 { color: var(--o52-text) !important; letter-spacing: -.035em; }
    p, label, .stMarkdown { color: #d8e1ed; }
    [data-testid="stMetric"] {
        background: linear-gradient(145deg, #162438, #111b2a);
        border: 1px solid var(--o52-border);
        border-radius: 15px;
        padding: 17px 18px;
        min-height: 116px;
        box-shadow: 0 8px 24px rgba(0,0,0,.12);
    }
    [data-testid="stMetricLabel"] p {
        color: var(--o52-muted) !important;
        font-size: .78rem !important;
        font-weight: 700 !important;
        letter-spacing: .06em;
        text-transform: uppercase;
    }
    [data-testid="stMetricValue"] {
        color: var(--o52-text) !important;
        font-weight: 800;
        font-size: 1.65rem !important;
    }
    [data-testid="stMetricDelta"] { font-size: .76rem; }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--o52-border) !important;
        border-radius: 16px !important;
        background: rgba(17,27,42,.66);
    }
    .o52-eyebrow {
        color: var(--o52-accent);
        font-family: 'DM Mono', monospace;
        font-size: .72rem;
        font-weight: 500;
        letter-spacing: .16em;
        text-transform: uppercase;
        margin-bottom: .55rem;
    }
    .o52-title {
        color: #f4f8fc;
        font-size: clamp(2rem, 3vw, 2.8rem);
        font-weight: 800;
        line-height: 1.08;
        letter-spacing: -.055em;
        margin: 0;
    }
    .o52-subtitle {
        color: var(--o52-muted);
        font-size: .94rem;
        margin-top: .65rem;
        max-width: 760px;
    }
    .o52-status {
        display: inline-flex;
        align-items: center;
        gap: .55rem;
        border: 1px solid var(--o52-border);
        background: rgba(21,34,53,.82);
        color: #c9d5e4;
        border-radius: 999px;
        padding: .48rem .8rem;
        font-size: .76rem;
        font-weight: 700;
        white-space: nowrap;
    }
    .o52-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
        background: var(--o52-amber);
        box-shadow: 0 0 12px currentColor;
    }
    .o52-dot.online { background: var(--o52-accent); }
    .o52-dot.offline { background: var(--o52-red); }
    .o52-section-note {
        color: var(--o52-muted);
        font-size: .82rem;
        margin-top: -.35rem;
        margin-bottom: .9rem;
    }
    .o52-panel-heading {
        color: #eef4fb;
        font-weight: 800;
        font-size: 1.02rem;
        letter-spacing: -.02em;
        margin-bottom: .15rem;
    }
    .o52-mono {
        font-family: 'DM Mono', monospace;
        color: var(--o52-muted);
        font-size: .75rem;
    }
    .stButton > button,
    .stDownloadButton > button,
    .stFormSubmitButton > button {
        border-radius: 10px;
        font-weight: 800;
        min-height: 2.55rem;
        border: 1px solid var(--o52-border);
        transition: background .18s ease, border-color .18s ease,
                    color .18s ease, transform .18s ease;
    }

    /* Mint action buttons use deep ink text for reliable contrast. */
    .stButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"],
    .stDownloadButton > button {
        background: #27d3b2 !important;
        color: #06221e !important;
        border: 1px solid #27d3b2 !important;
    }
    .stButton > button[kind="primary"] *,
    .stFormSubmitButton > button[kind="primary"] *,
    .stDownloadButton > button * {
        color: #06221e !important;
        fill: #06221e !important;
    }

    /* Secondary actions stay dark with bright, readable labels. */
    .stButton > button[kind="secondary"],
    .stFormSubmitButton > button[kind="secondary"] {
        background: #1b2b40 !important;
        color: #edf3fa !important;
        border: 1px solid rgba(148, 163, 184, .24) !important;
    }
    .stButton > button[kind="secondary"] *,
    .stFormSubmitButton > button[kind="secondary"] * {
        color: #edf3fa !important;
        fill: #edf3fa !important;
    }

    .stButton > button:hover,
    .stDownloadButton > button:hover,
    .stFormSubmitButton > button:hover {
        filter: brightness(1.08);
        transform: translateY(-1px);
    }
    [data-testid="stTabs"] button {
        font-weight: 700;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--o52-border);
        border-radius: 12px;
        overflow: hidden;
    }
    hr { border-color: var(--o52-border) !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Configuration and database
# ---------------------------------------------------------------------------
try:
    CONFIG = load_config()
except Exception as exc:
    st.error(f"Could not load configuration: {exc}")
    st.stop()

DB = CONFIG["database_path"]
with connect(DB) as db:
    init_db(db)


def read_df(sql: str, params: tuple = ()) -> pd.DataFrame:
    with connect(DB) as con:
        return pd.read_sql_query(sql, con, params=params)


def add_manual(table: str, cols: tuple[str, ...], values: tuple) -> None:
    allowed = {"experiment_sessions", "ground_truth", "reference_readings"}
    if table not in allowed:
        raise ValueError("Unsupported table")
    if not all(col.replace("_", "").isalnum() for col in cols):
        raise ValueError("Invalid column name")
    with connect(DB) as con:
        con.execute(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES "
            f"({','.join('?' for _ in values)})",
            values,
        )
        con.commit()


def nfmt(value, unit: str, precision: int = 3) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):.{precision}f} {unit}"


def section_heading(title: str, note: str | None = None) -> None:
    st.markdown(f"### {title}")
    if note:
        st.markdown(f'<div class="o52-section-note">{note}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Sidebar — one source of truth for connection settings
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div style="padding:0 0 1.1rem 0">
          <div style="font-family:'DM Mono',monospace;color:#27d3b2;
                      font-size:.72rem;letter-spacing:.18em;font-weight:500">
            O52 / ENERGY INTELLIGENCE
          </div>
          <div style="font-size:1.45rem;font-weight:800;color:#f2f6fb;
                      letter-spacing:-.05em;margin-top:.2rem">Control Center</div>
          <div style="color:#91a0b5;font-size:.76rem;margin-top:.2rem">
            Smart Energy Meter · Local console
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("#### Device connection")
    st.caption("Find your ESP32 on the current local Wi-Fi network and verify its /data response.")
    if "o52_address" not in st.session_state:
        st.session_state.o52_address = CONFIG["esp32_url"].removeprefix("http://").removeprefix("https://")
    if "scan_results" not in st.session_state:
        st.session_state.scan_results=[]

    if st.button("🔎 Find ESP32 automatically",use_container_width=True):
        with st.spinner("Scanning local /24 network(s) for valid O52 devices..."):
            try:
                scan=find_devices()
                st.session_state.scan_results=scan["devices"]
                st.session_state.scan_summary=scan
                if scan["devices"]:
                    st.success(f"Found {len(scan['devices'])} O52 device(s). Checked {scan['checked']} addresses.")
                else:
                    st.error("No valid O52 device found. Ensure ESP32 Wi-Fi firmware is running and PC is on the same LAN.")
                    st.caption(f"Networks searched: {', '.join(scan['networks']) or 'none'}")
            except Exception as exc:
                st.error(f"Network scan failed: {exc}")

    if st.session_state.scan_results:
        choices=st.session_state.scan_results
        discovered=st.selectbox("Discovered ESP32 device",options=choices,
             format_func=lambda x:f"{x['ip']}  ·  LED {x['led_v']:.2f} V  ·  Motor {x['motor_v']:.2f} V")
        if st.button("Use discovered address",use_container_width=True):
            st.session_state.o52_address=discovered["ip"]
            st.info("Address entered. Click 'Test connection', then 'Save verified address'.")
    address_entry = st.text_input(
        "ESP32 IP address", key="o52_address",
        placeholder="192.168.1.100",
        help="Enter device IP or hostname; do not append /data.")
    api_entry = st.text_input("API key (HTTP /motor authorization)",
        value=CONFIG.get("api_key", ""),type="password",key="o52_key")
    test_clicked=st.button("Test connection",use_container_width=True)
    save_clicked=st.button("Save verified address",type="primary",use_container_width=True)
    if test_clicked or save_clicked:
        try:
            candidate=CONFIG.copy()
            candidate["esp32_url"]=normalize_address(address_entry)
            candidate["api_key"]=api_entry
            started=time.perf_counter()
            api=DeviceAPI(candidate)
            packet=api.data()
            capabilities=api.capabilities()
            api.verify_motor_key()
            if not valid_o52_packet(packet):
                raise ValueError("Wrong device / invalid O52 JSON schema. Nothing was saved.")
            elapsed_ms=(time.perf_counter()-started)*1000
            st.success(f"Verified O52 HTTP motor firmware · HTTP {elapsed_ms:.0f} ms · LED {packet['led']['voltage_v']:.2f} V · Motor {packet['motor']['voltage_v']:.2f} V")
            if save_clicked:
                CONFIG=save_connection(candidate['esp32_url'],candidate['api_key'])
                st.session_state.o52_live_enabled=True
                st.success("Address saved. Live monitoring enabled automatically.")
        except Exception as exc:
            st.error(f"Wrong address or connection failed: {exc}")
            st.warning("Address NOT saved; choose another discovered IP or check Wi-Fi.")

    st.divider()
    st.markdown("#### Display settings")
    if 'o52_live_enabled' not in st.session_state:
        st.session_state.o52_live_enabled=True
    show_live = st.toggle(
        "Enable live device polling",
        key='o52_live_enabled',
        help="Refreshes telemetry and stores one sample every ~2 seconds while dashboard is open.",
    )
    point_limit = 600  # Only the live/history preview is limited; SQL date-filter exports are unlimited.
    st.divider()
    st.caption("LED control is physical-only. Fault reset requires an authorized RFID card.")
    st.caption("The collector runs independently and writes measurements to SQLite.")

# ---------------------------------------------------------------------------
# Live overview: this whole section refreshes (not just a small hidden panel).
# Also commits live readings to SQLite, so an open dashboard displays charts
# and creates Excel-exportable records even when collector.py is not launched.
# A separate collector remains recommended for uninterrupted 0.35s logging.
# ---------------------------------------------------------------------------
@st.fragment(run_every="4s")
def auto_refresh_overview():
    st.markdown('<div class="o52-eyebrow">O52 / SMART ENERGY METER</div>', unsafe_allow_html=True)
    head_left,head_right=st.columns([3.2,1.2],vertical_alignment="center")
    with head_left:
        st.markdown('<h1 class="o52-title">Energy overview</h1>',unsafe_allow_html=True)
        st.markdown('<div class="o52-subtitle">Live LED + Motor measurements, power and energy history.</div>',unsafe_allow_html=True)
    with head_right:
        st.markdown('<div class="o52-status"><span class="o52-dot"></span>'+
            (' LIVE MONITORING' if show_live else ' DEMO / HISTORY VIEW')+'</div>',unsafe_allow_html=True)
    live=None;error=None
    if show_live:
        try:
            live=DeviceAPI(CONFIG).data()
            if not valid_o52_packet(live):
                raise ValueError('Invalid O52 /data response')
            with connect(DB) as database:
                save_snapshot(database,live)
        except Exception as exc:
            error=str(exc)
    fresh=read_df('SELECT * FROM snapshots ORDER BY id DESC LIMIT ?', (point_limit,))
    if not fresh.empty:
        fresh=fresh.iloc[::-1].reset_index(drop=True)
        fresh['received_utc']=pd.to_datetime(fresh['received_utc'],utc=True)
    latest=fresh.iloc[-1] if not fresh.empty else None
    if live:
        total=float(live['total_load_power_w'])
        energy=float(live['total_load_energy_wh'])
        led_power=float(live['led']['power_w']); motor_power=float(live['motor']['power_w'])
    elif latest is not None:
        total=float(latest['total_power_w']);energy=float(latest['total_energy_wh'])
        led_power=float(latest['led_power_w']);motor_power=float(latest['motor_power_w'])
    else:
        total=energy=led_power=motor_power=None
    c1,c2,c3=st.columns([1,1,2])
    c1.markdown(f'<div class="o52-status">DEVICE · {"ONLINE" if live else "OFFLINE" if error else "NOT CONNECTED"}</div>',unsafe_allow_html=True)
    c2.markdown('<div class="o52-status">LOCAL DATABASE</div>',unsafe_allow_html=True)
    c3.caption(f'{len(fresh)} stored samples displayed · refreshed ~4s')
    cards=st.columns(4)
    cards[0].metric('TOTAL LOAD POWER',nfmt(total,'W',4) if total is not None else '—')
    cards[1].metric('ENERGY CONSUMED',nfmt(energy*1000,'mWh',2) if energy is not None else '—')
    cards[2].metric('LED CHANNEL',nfmt(led_power,'W',4) if led_power is not None else '—')
    cards[3].metric('MOTOR CHANNEL',nfmt(motor_power,'W',4) if motor_power is not None else '—')
    if error:
        st.warning('Live ESP32 connection failed: '+error)
    elif not show_live:
        st.info('ESP32 was found. Enable live device polling in the sidebar to start updating.')
    left,right=st.columns([1.65,1],gap='large')
    with left:
        with st.container(border=True):
            section_heading('Power profile','Updated automatically from saved measurements')
            if not fresh.empty:
                st.line_chart(fresh.set_index('received_utc')[['led_power_w','motor_power_w','total_power_w']],height=280)
            else:
                st.info('Waiting for first measurement...')
    with right:
        with st.container(border=True):
            section_heading('Channel distribution','Only channels exceeding 0.03700 W are shown')
            distribution = {
                'LED': channel_display_power(led_power),
                'Motor': channel_display_power(motor_power),
            }
            significant = {k: v for k, v in distribution.items() if v is not None}
            if significant:
                st.bar_chart(pd.DataFrame({'Power (W)': list(significant.values())},
                    index=list(significant)),height=210,horizontal=True)
                st.metric('Visible channel power',f'{sum(significant.values()):.5f} W')
            else:
                st.info('No channel above 0.03700 W; small standby/noise readings are hidden.')
            st.caption('Threshold: strictly greater than 0.03700 W for each channel. Only chart visibility is filtered; raw measurements and SQLite records remain unchanged.')
    if live:
        with st.container(border=True):
            section_heading('Live device telemetry','HTTP /data · approx. 4-second refresh')
            led=live['led'];motor=live['motor']
            left,right=st.columns(2)
            with left:
                st.markdown('**LED channel · INA219 0x40**')
                a,b,c=st.columns(3)
                a.metric('Voltage',nfmt(led['voltage_v'],'V'))
                b.metric('Current',nfmt(led['current_ma'],'mA',2))
                c.metric('LED count',str(live['led_count']))
            with right:
                st.markdown('**Motor channel · INA219 0x41**')
                a,b,c=st.columns(3)
                a.metric('Voltage',nfmt(motor['voltage_v'],'V'))
                b.metric('Current',nfmt(motor['current_ma'],'mA',2))
                c.metric('Motor state','RUNNING' if live['motor_running'] else 'STOPPED')
            # Safety banner must use fault_reason because LED count resets to zero
            # immediately after the four-LED protection rule triggers.
            for level, message in led_telemetry_alerts(live):
                if level == 'error': st.error(message)
                else: st.warning(message)
            motor_current_limit = float(st.session_state.get('o52_current_warn', 450))
            motor_voltage_limit = float(st.session_state.get('o52_volt_warn', 4.5))
            for level, message in motor_telemetry_alerts(live, motor_current_limit, motor_voltage_limit):
                if level == 'error': st.error(message)
                else: st.warning(message)
            # Preserve the existing Protection state panel.
            if live['fault_locked']:
                st.error('Protection state: FAULT LOCKED — '+str(live['fault_reason'])+' · Yetkili RFID kartı gereklidir.')
            else:
                st.success('Protection state: NORMAL')
            st.caption('Boot '+str(live['boot_id'])+' | Uptime '+str(live['uptime_ms'])+' ms | PWM '+str(live['pwm']))

# Unauthorized RFID events are stored by the EXISTING collector in SQLite.
# Alert only for NEW rows after this browser session starts; no stale historical popups.
@st.fragment(run_every="2s")
def rfid_access_notification():
    if "o52_rfid_seen_id" not in st.session_state:
        try:
            seed = read_df("SELECT COALESCE(MAX(id),0) AS max_id FROM events")
            st.session_state["o52_rfid_seen_id"] = int(seed.iloc[0]["max_id"])
        except Exception:
            st.session_state["o52_rfid_seen_id"] = 0
    if "o52_rfid_pending_notice" not in st.session_state:
        st.session_state["o52_rfid_pending_notice"] = None
    try:
        recent = read_df(
            "SELECT id, received_utc, code FROM events WHERE id > ? "
            "ORDER BY id ASC LIMIT 200",
            (int(st.session_state["o52_rfid_seen_id"]),),
        )
    except Exception as exc:
        st.caption(f"RFID bildirim izleme kullanılamıyor: {exc}")
        return
    if not recent.empty:
        st.session_state["o52_rfid_seen_id"] = int(recent.iloc[-1]["id"])
        denied = recent.loc[recent["code"] == "RFID_ACCESS_DENIED"]
        if not denied.empty:
            last_denied = denied.iloc[-1]
            st.session_state["o52_rfid_pending_notice"] = {
                "id": int(last_denied["id"]),
                "time": str(last_denied["received_utc"]),
                "count": len(denied),
            }
    notice = st.session_state.get("o52_rfid_pending_notice")
    if notice:
        with st.container(border=True):
            st.error("⛔ YETKİSİZ RFID KARTI! Erişim reddedildi. "
                     "Bu kartla koruma kilidi açılamaz.")
            st.caption(f"Son kayıt: {notice['time']} (UTC) · "
                       f"Bu kontrolde {notice['count']} reddedilen okuma")
            if st.button("Tamam — bildirimi kapat", type="primary",
                         key="o52_rfid_notice_ack", use_container_width=True):
                st.session_state["o52_rfid_pending_notice"] = None
                st.rerun(scope="fragment")
    else:
        st.caption("RFID güvenlik bildirimleri aktif · yeni yetkisiz kart okumaları burada gösterilir.")

rfid_access_notification()

auto_refresh_overview()

# Existing detailed export sections below also support data from the same DB.
# Main Streamlit render is event-based; these refresh with the full page rerun,
# while the important live dashboard above refreshes every 2 seconds.
history=read_df('SELECT * FROM snapshots ORDER BY id DESC LIMIT ?', (point_limit,))
if not history.empty:
    history=history.iloc[::-1].reset_index(drop=True)
    history['received_utc']=pd.to_datetime(history['received_utc'],utc=True)

# ---------------------------------------------------------------------------
# Existing workflows — retained below the redesigned overview
# ---------------------------------------------------------------------------
# HTTP motor command and live diagnostic panel. No COM port ownership.
# A tiny, event-driven command fragment. No charts, SQLite reads or polling here.
# This fragment reruns on clicks and every 2 seconds to detect automatic motor stop.
@st.fragment(run_every="2s")
def immediate_motor_controls():
    st.divider()
    section_heading("Motor Control & Diagnostics", "Direct ESP32 HTTP /motor · priority STOP · no MQTT")
    st.caption("STOP is sent before telemetry, graphs or SQLite logging; physical coast is not fixed by HTTP.")
    settings_left, settings_right = st.columns(2)
    with settings_left:
        requested_seconds = st.slider("Motor runtime (seconds)", 3, 20, 3, 1, key="o52_run_seconds")
        requested_pwm = st.slider("PWM speed control (120–180 / 255)", 120, 180, 120, 5, key="o52_pwm_slider")
        st.info(speed_label(requested_pwm))
    with settings_right:
        st.number_input("Current alert threshold (mA)", 50, 600, 450, 10, key="o52_current_warn")
        st.number_input("Voltage sag warning threshold (V)", 3.1, 5.5, 4.5, 0.1, key="o52_volt_warn")
    # UI state is acknowledged by device; not merely a click animation.
    # UNKNOWN keeps STOP enabled but prevents potentially duplicate STARTs.
    if "o52_motor_ui_state" not in st.session_state:
        st.session_state["o52_motor_ui_state"] = "UNKNOWN"
    if "o52_motor_pending" not in st.session_state:
        st.session_state["o52_motor_pending"] = None

    ui_state = st.session_state["o52_motor_ui_state"]
    pending = st.session_state["o52_motor_pending"]
    busy = pending is not None
    # User-requested order: START on LEFT, STOP on RIGHT.
    start_col, stop_col = st.columns([1, 1.25])
    with start_col:
        start_clicked = st.button(
            "⏳ START gönderiliyor…" if pending == "start" else "▶ START MOTOR",
            use_container_width=True, key="start_http", type="secondary",
            disabled=busy or ui_state in ("RUNNING", "UNKNOWN_AFTER_START") or st.session_state.get("o52_motor_fault_locked", False),
            help="Bir START komutu gönderilir; yanıt gelene kadar tekrar basılamaz.",
        )
    with stop_col:
        stop_clicked = st.button(
            "⏳ STOP gönderiliyor…" if pending == "stop" else "■ STOP MOTOR (FAST HTTP)",
            use_container_width=True, key="stop_http", type="primary",
            disabled=busy or ui_state == "STOPPED",
            help="STOP komutu yalnızca bir kez gönderilir ve ESP32 yanıtı beklenir.",
        )

    if start_clicked or stop_clicked:
        action = "stop" if stop_clicked else "start"
        st.session_state["o52_motor_pending"] = action
        st.session_state["o52_motor_pending_pwm"] = int(requested_pwm)
        st.session_state["o52_motor_pending_seconds"] = int(requested_seconds)
        st.rerun(scope="fragment")

    pending = st.session_state["o52_motor_pending"]
    if pending is not None:
        st.info(f"{pending.upper()} butonuna basıldı. Komut ESP32'ye gönderiliyor; ikinci basış engellendi.")
        try:
            result = send_motor_fast(
                CONFIG, action=pending,
                pwm=st.session_state["o52_motor_pending_pwm"],
                duration_s=st.session_state["o52_motor_pending_seconds"],
            )
            st.session_state["o52_last_motor_result"] = result
            st.session_state["o52_motor_ui_state"] = "RUNNING" if pending == "start" else "STOPPED"
            # Log only AFTER HTTP command; never wait for SQLite before sending STOP.
            try:
                with connect(DB) as db:
                    record_motor_http(
                        db, pending,
                        st.session_state["o52_motor_pending_seconds"] if pending == "start" else None,
                        st.session_state["o52_motor_pending_pwm"] if pending == "start" else None,
                        "ACCEPTED", str(result["response"]),
                    )
            except Exception as db_exc:
                st.warning("Komut onaylandı fakat SQLite kayıt hatası: " + str(db_exc))
        except Exception as exc:
            st.session_state["o52_last_motor_result"] = {"action": pending, "error": str(exc)}
            # A timeout cannot prove START was not executed. Prevent duplicate START.
            st.session_state["o52_motor_ui_state"] = (
                "UNKNOWN_AFTER_START" if pending == "start" else "UNKNOWN"
            )
        finally:
            st.session_state["o52_motor_pending"] = None
        st.rerun(scope="fragment")

    # Keep the motor controls synchronised with the ACTUAL ESP32 state.
    # Crucially, this poll is AFTER the START/STOP click handler: STOP never
    # waits for a GET /data call before the POST /motor command is sent.
    # When firmware's duration_s expires, /data reports motor_running=False;
    # the next fragment refresh re-enables START without requiring STOP.
    # On a timeout, retain the last known state: do not assume STOPPED.
    if st.session_state.get("o52_motor_pending") is None:
        try:
            live_motor = probe_motor_http(CONFIG)
            if "motor_running" not in live_motor:
                raise ValueError("/data yanıtında motor_running alanı yok")
            motor_is_running = live_motor["motor_running"]
            if not isinstance(motor_is_running, bool):
                raise ValueError("motor_running boolean değil")
            new_state = "RUNNING" if motor_is_running else "STOPPED"
            was_state = st.session_state.get("o52_motor_ui_state")
            st.session_state["o52_motor_ui_state"] = new_state
            st.session_state["o52_motor_live_online"] = True
            st.session_state["o52_motor_fault_locked"] = bool(live_motor.get("fault_locked", False))
            if was_state != new_state:
                st.rerun(scope="fragment")
        except Exception as poll_exc:
            st.session_state["o52_motor_live_online"] = False
            st.caption("Motor durumuna erişilemiyor; güvenlik için START durumu "
                       "tahmin edilmiyor. " + str(poll_exc))

    last = st.session_state.get("o52_last_motor_result")
    if last:
        if "error" in last:
            st.error(f"{last['action'].upper()} komutu onaylanamadı: {last['error']}")
            st.caption("START tekrarına basmadan önce motor durumunu kontrol et; STOP güvenli seçenek olarak kullanılabilir.")
        else:
            st.success(f"✓ {last['action'].upper()} BASILDI — ESP32 HTTP ONAYI · "
                       f"{last['elapsed_ms']:.1f} ms · {last['response']}")
            if last['action'] == 'stop':
                st.caption("HTTP onayı rotorun mekanik olarak tamamen durduğunu kanıtlamaz.")
    actual_ui_state = st.session_state.get("o52_motor_ui_state", ui_state)
    if actual_ui_state == "RUNNING":
        st.caption("Motor çalışıyor: START kilitli, STOP etkin.")
    elif actual_ui_state == "STOPPED":
        st.caption("Motor duruyor: START yeniden kullanılabilir; STOP gerekli değil.")
    if st.session_state.get("o52_motor_fault_locked", False):
        st.error("ESP32 koruma kilidi aktif. START ancak firmware izin verirse çalışır; RFID reset gerekebilir.")
    st.caption("Keep motor shaft free. Firmware protection and RFID authorization stay unchanged.")

immediate_motor_controls()

# Diagnostic data is isolated from the STOP click, and refreshed less often.
@st.fragment(run_every="5s")
def refreshed_motor_diagnostics():
    st.markdown("#### Motor live diagnostics")
    try:
        snap=probe_motor_http(CONFIG)
    except Exception as exc:
        snap=None
        st.warning(f"ESP32 telemetry unavailable: {exc}")
    if snap:
        if snap.get("fault_locked"):
            st.error(f"FAULT LOCKED: {snap.get('fault_reason','UNKNOWN')} — RFID reset required")
        m=snap['motor'];running=bool(snap['motor_running'])
        # The 2-second motor control fragment owns button state synchronisation.
        # This diagnostics fragment is display-only to avoid cross-fragment races.
        cols=st.columns(5)
        for col,label,value in zip(cols,["Motor","Current","Voltage","Input power","PWM"],
            ["RUNNING" if running else "STOPPED",f"{m['current_ma']:.2f} mA",f"{m['voltage_v']:.3f} V",f"{m['power_w']:.3f} W",str(snap.get('pwm',0))]):
            col.metric(label,value)
        if running and float(m['current_ma'])>=float(st.session_state.get('o52_current_warn',450)):
            st.error("HIGH MOTOR CURRENT — dashboard warning threshold")
        if running and float(m['voltage_v'])<float(st.session_state.get('o52_volt_warn',4.5)):
            st.warning("SUPPLY SAG — dashboard warning threshold")
        if running:st.caption(f"Remaining runtime: {snap.get('motor_remaining_ms','—')} ms")
    # Diagnostics below are deliberately off the immediate command path.
    frame=read_df("SELECT received_utc,motor_current_ma,motor_voltage_v,motor_power_w FROM snapshots ORDER BY id DESC LIMIT 250")
    if not frame.empty:
        frame=frame.iloc[::-1].copy();frame['received_utc']=pd.to_datetime(frame['received_utc'],utc=True)
        graph_options={'Current (mA)':'motor_current_ma','Input power (W)':'motor_power_w',
                       'Voltage (V)':'motor_voltage_v'}
        selected=st.selectbox('Motor diagnostic graph',list(graph_options),key='o52_motor_graph_selector')
        st.line_chart(frame.set_index('received_utc')[[graph_options[selected]]],height=200)
    with st.expander("Motor command history"):
        st.dataframe(read_df("SELECT * FROM http_motor_commands ORDER BY id DESC LIMIT 30"),
                     use_container_width=True,hide_index=True)

with connect(DB) as motor_db:create_motor_log(motor_db)
refreshed_motor_diagnostics()

# ---------------------------------------------------------------------------
# All-data Excel export + recent measurement charts update every 30 seconds.
# The 600-row preview limit NEVER limits full or date-filtered downloads.
# ---------------------------------------------------------------------------
@st.fragment(run_every="30s")
def refreshed_exports_and_history():
    history = read_df("SELECT * FROM snapshots ORDER BY id DESC LIMIT 600")
    if not history.empty:
        history = history.iloc[::-1].reset_index(drop=True)
        history["received_utc"] = pd.to_datetime(history["received_utc"], utc=True)
    st.divider()
    section_heading("Excel exports", "Automatically refreshed every 30 seconds · full SQLite archive, no 600-sample cap")
    try:
        all_tables = read_tables(DB)
        st.download_button(
            "⬇ Download ALL records · Excel (.xlsx)",
            data=workbook_bytes(all_tables),
            file_name="O52_All_SQLite_Records.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="o52_all_excel_download",
        )
        st.caption(f"{len(all_tables['snapshots']):,} measurement rows · {len(all_tables['events']):,} events · complete history from SQLite. Download is independent of date filtering.")
    except Exception as exc:
        st.error(f"Excel export unavailable: {exc}")

    st.divider()
    section_heading("Measurement history", "Recent 600 samples on screen · automatically refreshed every 30 seconds. Date/time-based chart downloads are in SQLite Date-Range Explorer below.")
    if history.empty:
        st.info("No records available yet. Start collector.py to store measurements.")
        return
    tab1, tab2, tab3 = st.tabs(["Power & energy", "Current & voltage", "Recent raw records"])
    with tab1:
        for columns in (["led_power_w", "motor_power_w", "total_power_w"],
                        ["led_energy_wh", "motor_energy_wh", "total_energy_wh"]):
            valid=[col for col in columns if col in history.columns]
            if valid: st.line_chart(history.set_index("received_utc")[valid])
    with tab2:
        for columns in (["led_current_ma", "motor_current_ma"],
                        ["led_voltage_v", "motor_voltage_v"]):
            valid=[col for col in columns if col in history.columns]
            if valid: st.line_chart(history.set_index("received_utc")[valid])
    with tab3:
        st.dataframe(history.iloc[::-1], use_container_width=True, hide_index=True)
        st.caption("For arbitrary date/time and complete exports, use SQLite Date-Range Explorer.")


refreshed_exports_and_history()

# ---------------------------------------------------------------------------
# Local date + clock time: frozen end bound until Refresh is clicked.
# Date filters include entire selected ending minute.
# ---------------------------------------------------------------------------
st.divider()
section_heading("SQLite Date-Range Explorer", "Türkiye tarih ve saatine göre filtreleme · Tek tablo CSV indirmesi · Seçili grafik PNG/CSV.")
now_local = datetime.now(ZoneInfo("Europe/Istanbul"))
if "o52_range_start_date" not in st.session_state:
    st.session_state["o52_range_start_date"] = now_local.date() - timedelta(days=7)
if "o52_range_start_time" not in st.session_state:
    st.session_state["o52_range_start_time"] = clock_time(0, 0)
if "o52_range_end_date" not in st.session_state:
    st.session_state["o52_range_end_date"] = now_local.date()
if "o52_range_end_time" not in st.session_state:
    st.session_state["o52_range_end_time"] = clock_time(now_local.hour, now_local.minute)

if st.button("↻ Refresh end time to current Türkiye time", key="o52_refresh_filter_end"):
    updated = datetime.now(ZoneInfo("Europe/Istanbul"))
    st.session_state["o52_range_end_date"] = updated.date()
    st.session_state["o52_range_end_time"] = clock_time(updated.hour, updated.minute)
    st.success("End time updated. Filter and downloads now use this new end time.")

c_start_date,c_start_time,c_end_date,c_end_time = st.columns(4)
with c_start_date:
    date_from = st.date_input("Start date (Türkiye)", key="o52_range_start_date", format="DD/MM/YYYY")
with c_start_time:
    time_from = st.time_input("Start time", key="o52_range_start_time", step=60)
with c_end_date:
    date_to = st.date_input("End date (Türkiye)", key="o52_range_end_date", format="DD/MM/YYYY")
with c_end_time:
    time_to = st.time_input("End time", key="o52_range_end_time", step=60)

st.caption("Start time defaults to 00:00. End time is captured once when the page is first opened; it does NOT advance automatically. Only the Refresh button updates it to now. The ending minute is included.")
if (date_from, time_from) > (date_to, time_to):
    st.error("Start date/time must be at or before the end date/time.")
else:
    dataset_labels = {
        "snapshots": "Measurements (LED / Motor)",
        "events": "ESP32 events",
        "http_motor_commands": "HTTP motor commands",
        "collector_log": "Connection diagnostics",
        "alarm_evaluation": "Alarm evaluation",
    }
    dataset = st.selectbox("SQLite dataset", list(dataset_labels), format_func=dataset_labels.get,
                           key="o52_filter_dataset")
    try:
        matched = read_date_range(DB, date_from, date_to, start_time=time_from, end_time=time_to)
        current_limit=float(st.session_state.get("o52_current_warn", 450.0))
        voltage_limit=float(st.session_state.get("o52_volt_warn", 4.5))
        if dataset == "alarm_evaluation":
            selected = make_alarm_evaluation(matched, current_limit, voltage_limit)
        else:
            selected = matched[dataset]
        low, high = utc_bounds(date_from, date_to, start_time=time_from, end_time=time_to)
        st.metric("Records in selected date/time window", len(selected))
        st.caption(
            "Kayıtlar Türkiye saatine (UTC+03:00) çevrilerek GG.AA.YYYY SS:DD:SS "
            "biçiminde gösterilir. Orijinal UTC ve milisaniye değerleri SQLite'da korunur. "
            "Filtre, 600 örnekle sınırlı değildir."
        )
        if dataset == "alarm_evaluation":
            st.info(
                f"Alarm değerlendirmesi: ESP32'nin gerçek koruma olayları ile "
                f"ölçümlerden türetilen uyarılar. Motor eşikleri: akım > {current_limit:g} mA, "
                f"gerilim < {voltage_limit:g} V. 3 LED uyarısı yük politikasıdır; "
                "tek başına ölçülmüş aşırı akım değildir."
            )
        st.dataframe(format_local_table(selected.tail(2500).iloc[::-1]), use_container_width=True, hide_index=True)
        if len(selected)>2500:
            st.info("Ekranda son 2.500 satır gösterilir; CSV dosyası seçilen zaman aralığındaki bütün satırları içerir.")
        suffix=f"{date_from}_{time_from.strftime('%H%M')}_to_{date_to}_{time_to.strftime('%H%M')}"
        st.download_button(
            "⬇ Download selected table CSV",
            format_csv(selected),
            file_name=f"O52_{dataset}_{suffix}.csv",mime="text/csv",
            use_container_width=True,key="o52_filtered_csv",
        )
        st.divider()
        st.markdown("#### Charts from the selected date/time window")
        st.caption("Choose graph(s); only the rows within your date/time filter will be shown and exported. No 600-sample cap.")
        chart_specs={
            "Power (W)": (["led_power_w","motor_power_w","total_power_w"],"W"),
            "Voltage (V)": (["led_voltage_v","motor_voltage_v"],"V"),
            "Current (mA)": (["led_current_ma","motor_current_ma"],"mA"),
            "Energy (Wh)": (["led_energy_wh","motor_energy_wh","total_energy_wh"],"Wh"),
        }
        chosen=st.multiselect("Select charts to view and download", list(chart_specs),
                             default=["Power (W)"],key="o52_filtered_charts")
        graph=matched.get("snapshots",pd.DataFrame())
        if chosen and not graph.empty:
            graph=graph.copy()
            graph["received_utc"]=pd.to_datetime(graph["received_utc"],utc=True)
            for label in chosen:
                series,unit=chart_specs[label]
                cols=[col for col in series if col in graph.columns]
                if not cols:continue
                st.markdown(f"**{label}**")
                st.line_chart(graph.set_index("received_utc")[cols],height=240)
                d1,d2=st.columns(2)
                clean_name=label.split(" (")[0]
                with d1:
                    st.download_button(f"⬇ {clean_name} chart PNG",
                        chart_png(graph,cols,f"O52 {clean_name}: {suffix}",unit),
                        file_name=f"O52_{clean_name}_{suffix}.png",mime="image/png",
                        use_container_width=True,key=f"o52_filtered_png_{clean_name}")
                with d2:
                    st.download_button(f"⬇ {clean_name} chart data CSV",
                        graph[["received_utc"]+cols].to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"O52_{clean_name}_{suffix}.csv",mime="text/csv",
                        use_container_width=True,key=f"o52_filtered_chart_csv_{clean_name}")
        elif chosen:
            st.info("No measurements in this date/time window; charts cannot be generated.")
        else:
            st.caption("Choose at least one chart to view or export.")
    except Exception as exc:
        st.error(f"Date/time filter or export failed: {exc}")

st.divider()
section_heading("Security & event audit", "RFID access, protection events and collector diagnostics")
events = read_df("SELECT * FROM events ORDER BY id DESC LIMIT 300")
if events.empty:
    st.info("No event records available.")
else:
    st.dataframe(events, use_container_width=True, hide_index=True)
    st.download_button(
        "Export event log CSV",
        events.to_csv(index=False).encode("utf-8-sig"),
        "o52_events.csv",
        "text/csv",
    )
issues = read_df("SELECT * FROM collector_log ORDER BY id DESC LIMIT 50")
with st.expander("Collector issues & event-gap audit"):
    st.dataframe(issues, use_container_width=True, hide_index=True)
    st.caption(
        "EVENT_GAP indicates events missed when the ESP32's 96-event buffer is full. "
        "HTTP delay is not the same as physical event duration."
    )

st.divider()
st.caption(
    "O52 is an educational 5 V DC prototype. INA219 is not a fast short-circuit "
    "protection device or a certified energy disconnect."
)
