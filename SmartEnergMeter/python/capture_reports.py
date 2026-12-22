"""On-demand interval Excel capture plus full, perpetual SQLite history."""
from __future__ import annotations
import os
import tempfile
from pathlib import Path
import sqlite3
import pandas as pd
from o52_core import utcnow, connect
from exports import workbook_bytes, TABLES


def init_captures(db: sqlite3.Connection) -> None:
    db.execute('''CREATE TABLE IF NOT EXISTS excel_captures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        started_utc TEXT NOT NULL,
        stopped_utc TEXT,
        CHECK(stopped_utc IS NULL OR stopped_utc >= started_utc)
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_excel_capture_started ON excel_captures(started_utc)')
    db.commit()


def start_capture(db: sqlite3.Connection, name: str = 'Graph recording') -> int:
    init_captures(db)
    if db.execute('SELECT id FROM excel_captures WHERE stopped_utc IS NULL').fetchone():
        raise ValueError('A recording session is already active')
    row=db.execute('INSERT INTO excel_captures(name,started_utc) VALUES(?,?)',
                   (str(name).strip()[:80] or 'Graph recording',utcnow()))
    db.commit()
    return int(row.lastrowid)


def stop_capture(db: sqlite3.Connection) -> None:
    init_captures(db)
    db.execute('UPDATE excel_captures SET stopped_utc=? WHERE stopped_utc IS NULL',(utcnow(),))
    db.commit()


def captures(db: sqlite3.Connection):
    init_captures(db)
    return db.execute('SELECT * FROM excel_captures ORDER BY id DESC').fetchall()


def capture_tables(db_path: Path, capture_id: int) -> dict[str,pd.DataFrame]:
    with connect(Path(db_path)) as db:
        init_captures(db)
        run=db.execute('SELECT * FROM excel_captures WHERE id=?',(capture_id,)).fetchone()
        if run is None:raise ValueError('Unknown capture session')
        start=run['started_utc'];end=run['stopped_utc'] or utcnow()
        meta={
            'snapshots':'received_utc', 'events':'received_utc',
            'motor_commands':'created_utc', 'http_motor_commands':'created_utc', 'collector_log':'received_utc',
            'experiment_sessions':'started_utc','reference_readings':'recorded_utc',
            'ground_truth':'recorded_utc'
        }
        existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        out={}
        for table in TABLES:
            if table not in existing:out[table]=pd.DataFrame();continue
            col=meta[table]
            out[table]=pd.read_sql_query(
                f'SELECT * FROM {table} WHERE {col}>=? AND {col}<=? ORDER BY id',
                db,params=(start,end))
        return out


def capture_xlsx(db_path: Path, capture_id: int) -> bytes:
    return workbook_bytes(capture_tables(db_path,capture_id))


def export_active_capture(db_path: Path, folder: Path) -> Path | None:
    with connect(Path(db_path)) as db:
        init_captures(db)
        active=db.execute('SELECT id FROM excel_captures WHERE stopped_utc IS NULL ORDER BY id DESC LIMIT 1').fetchone()
    if active is None:return None
    capture_id=int(active[0])
    data=capture_xlsx(db_path,capture_id)
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    output=folder/f'O52_Graph_Recording_{capture_id}.xlsx'
    with tempfile.NamedTemporaryFile(dir=folder,delete=False,suffix='.tmp') as f:
        f.write(data);tmp=Path(f.name)
    try:os.replace(tmp,output)
    finally:tmp.unlink(missing_ok=True)
    return output
