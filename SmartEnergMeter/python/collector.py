"""O52 HTTP-only collection loop: ESP32 /data + /events -> SQLite + Excel."""
from __future__ import annotations
import argparse
import logging
import time
from pathlib import Path
from o52_core import load_config,DeviceAPI,connect,init_db,collect_once,log_issue,create_motor_log
from capture_reports import init_captures,export_active_capture
from exports import export_to_file

log=logging.getLogger("o52.collector")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--verbose",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    last_excel=0.0
    offline=False
    with connect(load_config()["database_path"]) as db:
        init_db(db);create_motor_log(db);init_captures(db)
        while True:
            cfg=load_config()  # IP changes from Streamlit take effect without restart.
            try:
                result=collect_once(DeviceAPI(cfg),db)
                s=result["snapshot"]
                if offline:log.info("HTTP connection restored")
                offline=False
                if args.verbose:
                    log.info("HTTP %s boot=%s uptime=%s LED=%.2fmA MOTOR=%.2fmA events=%s",
                        cfg["esp32_url"],s["boot_id"],s["uptime_ms"],
                        s["led"]["current_ma"],s["motor"]["current_ma"],result["events_new"])
                if result["event_gap"]:log.warning("Some events overwritten on ESP32; see collector_log")
                if time.monotonic()-last_excel>=max(10,float(cfg.get("excel_update_seconds",30))):
                    folder=Path(cfg["database_path"]).parent.parent/"exports"
                    try:
                        export_to_file(cfg["database_path"],folder/"O52_Records.xlsx")
                        export_active_capture(cfg["database_path"],folder)
                        last_excel=time.monotonic()
                    except Exception as e:log.warning("Excel mirror: %s",e)
            except Exception as e:
                db.rollback()
                if not offline:
                    log.warning("HTTP unavailable: %s",e)
                    try:log_issue(db,"CONNECTION_ERROR",str(e));db.commit()
                    except Exception:db.rollback()
                offline=True
            if args.once:break
            time.sleep(cfg["poll_seconds"])

if __name__=="__main__":main()
