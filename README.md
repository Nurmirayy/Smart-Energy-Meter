# Smart Energy Meter Dashboard and Alerts

This project is prepared in accordance with the course's `O52` Implementation / Smart Utilities theme: *Measure/simulate electrical load and notify of unusual consumption safely*. Evaluation: **reading error, event latency, alert precision**. Minimum requirements for academic submission: sensing, connectivity, processing, visualization/actuation; justification of architecture and technology decisions; experimental results. The code and test infrastructure are ready; **end-to-end operation and experiments on real hardware are not yet considered completed**.

## System Architecture

`LED / Motor -> separate INA219 0x40/0x41 -> ESP32-S3 (protection, LED timer, RFID, motor PWM) -> Wi-Fi HTTP -> Python collector -> SQLite -> Excel -> Streamlit chart, IP Finder, HTTP Motor Start/Stop`.

## Features

- 3 buttons, LED1 / LED2 / LED3+4, 10-second timer refresh upon pressing again, protection lockout when four LEDs are requested.
- Motor: **3–20 seconds** on the ESP32 side, **PWM 120–180**, start/stop HTTP; the old three-second limitation has been removed. Starting is rejected if the motor is locked or if the initial supply voltage is not 4.5–5.5 V.
- INA219: voltage, current, electrical input power, and cumulative energy measurements of the LED and motor; **no RPM sensor**, actual RPM is not displayed. Open-loop target-RPM/PWM estimation can be done with two actual tachometer measurements.
- Firmware enforces local protection and duration even without Wi-Fi. Safety thresholds of 600mA/250ms and 3.0V/150ms are **experimental/preset**, not hardware protection.
- RFID: Admin UID `E2:2F:3C:02` resets under safe conditions; the other card `43:F9:53:2D` is rejected. UID can be cloned, it is for educational demonstration. **No remote reset path**.
- API: `GET /data`, `/status`, `/capabilities`, `/auth`, `/events?after=n`; `POST /motor` requires `X-API-Key`, `action=start&pwm=120&duration_s=3` or `action=stop`.
- Streamlit: automatic live monitoring, private network IP Finder (rejects wrong O52 firmware), saving verified IP, HTTP motor, electrical alert thresholds, SQLite by time range, Excel/CSV, PNG charts, optional start/stop recording, and downloading all records as Excel.
- Collector: independent process, measurement+event collection over Wi-Fi; SQLite as single source of truth. Excel copy every 30 seconds; reconnection on interruption, restart, and ring-buffer loss report. 48-event RAM ring; overflowing events cannot be recovered.

## Setup (Windows PowerShell 5.1, Python 3.12; `tzdata` is installed for the Windows date filter)

### 1) Arduino Firmware

1. Fill in the `O52_WIFI_SSID`, `O52_WIFI_PASSWORD`, and **at least 16-character random** `O52_API_KEY` fields in `firmware/O52_HTTP_Final/config.h`. Do not share the `config.h` file with anyone.
2. Open `O52_HTTP_Final.ino` in Arduino IDE. Board `ESP32S3 Dev Module`; install Arduino-ESP32 core 3.x and the `Adafruit INA219`, `Adafruit BusIO`, `MFRC522` libraries. Upload while external 5V is off.
3. Serial monitor (115200): verify `[READY]`, `[WIFI] CONNECTED`, and `ESP32 IP` values. After checking the hardware polarities/wires, RFID, and the two INA219 addresses, turn on the regulated low-voltage power supply.

### 2) Python / Streamlit

PowerShell in the project folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Copy `config/config.example.json` as `config/config.json`; enter the `esp32_url` IP and the **same** API key as in the firmware. The interface can also perform the copy on first launch, but you must enter the key. Do not share the `config.json` file either.

Initial HTTP check:

```powershell
Invoke-RestMethod http://ESP32_IP/capabilities
Invoke-RestMethod http://ESP32_IP/data
```

Terminal 1 (continuous collector):

```powershell
.\.venv\Scripts\python.exe python\collector.py --verbose
```

Terminal 2 (interface):

```powershell
.\.venv\Scripts\python.exe -m streamlit run python\app.py
```

Non-hardware HTTP/key verification test: `.\.venv\Scripts\python.exe python\smoke_test.py`.

Open `http://localhost:8501` in the browser; `Find ESP32 automatically` > `Use discovered address` > `Test connection` > `Save verified address`. The test verifies the **new `O52_HTTP_FINAL` firmware and the correct API key via `/auth`**; it rejects the old `/data` firmware and incorrect keys. Then select the motor duration and PWM, test **3 seconds PWM120** first. Check the supply voltage drop under normal motor load. Then gradually increase the duration.

### 3) Recording, Excel, and Analysis

As long as the collector is running, SQLite continuously records (`data/o52_final.db`), independent of the start recording button. With `Excel Graph Recording`, you can automatically refresh a separate record as XLSX between the start and end times. `Download all records · Excel` gives the entire history; `SQLite Date-Range Explorer` filters by Turkey local dates and downloads Excel, CSV, and PNG.

To export the results:

```powershell
.\.venv\Scripts\python.exe python\export_analysis.py
.\.venv\Scripts\python.exe -m pytest tests -q
```

**File editing:** firmware `.ino`, interface `python/app.py`, data collection `python/collector.py`, HTTP+SQLite `python/o52_core.py`, Excel `python/exports.py`, IP Finder `python/ip_finder.py`, date filter `python/date_reports.py`. All editable source code.

## Limitations and Safety

- INA219 measures the **motor driver power supply input**; it does not measure shaft speed, torque, efficiency, or actual motor winding current. PWM=120/180 is not RPM. Speed expressions are only PWM levels; an external tachometer is required for true RPM calibration.
- There is a timeout and software alarm on the ESP32 side; these are **not a hardware overcurrent fuse or short-circuit protection**. Previously, a ~1V drop was observed on the shared 5V line while the motor was running; check the power supply's CV/CC and wire contacts.
- The API key is transmitted in plain text over HTTP; **trusted local Wi-Fi only**, no port forwarding to the internet. If your home/school isolated network is different, there may be no connection. RFID UID verification can be spoofed.
- Although the graphing, logging, and infrastructure code are complete, the **actual experimental results** for `reading error`, `event latency`, `alert precision`, reliability, and energy optimization in the course report can only be filled in after they are measured and recorded. Document: `docs/EXPERIMENTS_AND_RUBRIC.md`.
- To avoid mixing up two old databases, `data/energy_legacy.db` is for archive only; a new SQLite database is automatically created for new measurements.
