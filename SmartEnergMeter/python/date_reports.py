"""Date-range SQLite exports. Dates entered as Turkey local calendar dates;
database timestamps remain UTC ISO-8601 (inclusive start, exclusive next day).
"""
from __future__ import annotations
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import sqlite3
import pandas as pd

ISTANBUL = ZoneInfo('Europe/Istanbul')
DATE_COLUMNS = {
    'snapshots':'received_utc',
    'events':'received_utc',
    'collector_log':'received_utc',
    'experiment_sessions':'started_utc',
    'reference_readings':'recorded_utc',
    'ground_truth':'recorded_utc',
    'motor_commands':'created_utc',
    'http_motor_commands':'created_utc',
}


def utc_bounds(start: date, end: date, start_time: time | None = None,
               end_time: time | None = None):
    """UTC ISO interval, left-closed/right-open.

    Without explicit times, preserves existing whole-calendar-day semantics.
    With end_time HH:MM, includes the *entire* selected minute.
    """
    if not isinstance(start,date) or not isinstance(end,date):
        raise ValueError('Both start and end must be dates')
    if start_time is not None and not isinstance(start_time,time):
        raise ValueError('start_time must be a time')
    if end_time is not None and not isinstance(end_time,time):
        raise ValueError('end_time must be a time')
    begin=datetime.combine(start,start_time or time.min,tzinfo=ISTANBUL)
    if end_time is None:
        finish=datetime.combine(end+timedelta(days=1),time.min,tzinfo=ISTANBUL)
    else:
        # Include HH:MM:00 through HH:MM:59.999999.
        finish=datetime.combine(end,end_time,tzinfo=ISTANBUL).replace(second=0,microsecond=0)+timedelta(minutes=1)
    if finish<=begin:
        raise ValueError('Start timestamp must precede end timestamp')
    return (begin.astimezone(timezone.utc).isoformat(timespec='milliseconds'),
            finish.astimezone(timezone.utc).isoformat(timespec='milliseconds'))


def read_date_range(db_path, start: date, end: date, tables=None,
                    start_time: time | None = None, end_time: time | None = None):
    low, high=utc_bounds(start,end,start_time=start_time,end_time=end_time)
    table_names=list(tables or DATE_COLUMNS.keys())
    if not set(table_names).issubset(DATE_COLUMNS):
        raise ValueError('Invalid table selection')
    result={}
    with sqlite3.connect(str(db_path), timeout=15) as conn:
        existing={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in table_names:
            if table not in existing:
                result[table]=pd.DataFrame()
                continue
            col=DATE_COLUMNS[table]
            result[table]=pd.read_sql_query(
                f'SELECT * FROM {table} WHERE {col} >= ? AND {col} < ? ORDER BY {col}, id',
                conn, params=(low,high))
    return result


def limit_for_display(frame: pd.DataFrame, count=2500):
    return frame.tail(count).copy()
