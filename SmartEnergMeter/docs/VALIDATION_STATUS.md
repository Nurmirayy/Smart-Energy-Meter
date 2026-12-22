# Verification status — 13 December 2026

## Verified in the generation environment

- 15 automated Python unit/integration/mock-contract tests passed.
- Python syntax check (`python -m compileall`) passed.
- SQLite snapshot and event-sequence idempotence, reboot event-cursor, paged event fetch, date range UTC+03, motor command HTTP request shape/header, workbook (XLSX ZIP) export and chart generation passed under unit tests.
- Full bundle ZIP integrity and absence of BAT files checked.

## Not verifiable in the generation environment

- Arduino-ESP32 3.x firmware compilation (Arduino CLI/core unavailable locally).
- Physical ESP32 0x40 / 0x41 / RC522 / LED / DRV8833 interaction with newly combined HTTP firmware.
- Motor exactly 3–20s at selected PWM, voltage sag, thermal response, RFID reset; must be checked on user's device with safe 3s test first.
- Actual event-to-load cutoff latency, multimeter reference measurement error, alarm precision and recall, energy optimization, Wi-Fi resilience long-run metrics. All require measured experiments.

Do not label software unit tests as proof that the real motor's electromechanical speed or protection is calibrated. Always record experimental setup, supply CV/CC, timestamps and ground truth.
