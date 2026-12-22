"""Export actual SQLite measurements as Excel workbook + downloadable chart images."""
from __future__ import annotations
import io
import os
import tempfile
from pathlib import Path
import pandas as pd
import xlsxwriter

TABLES = ('snapshots','events','collector_log','experiment_sessions','reference_readings','ground_truth','http_motor_commands')


def read_tables(db_path: Path) -> dict[str,pd.DataFrame]:
    import sqlite3
    with sqlite3.connect(str(db_path),timeout=15) as conn:
        existing={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {name:pd.read_sql_query(f'SELECT * FROM {name} ORDER BY id',conn)
                if name in existing else pd.DataFrame() for name in TABLES}


def workbook_bytes(tables: dict[str,pd.DataFrame]) -> bytes:
    """Write a fresh workbook rather than mutating one being read by Excel."""
    target=io.BytesIO()
    with pd.ExcelWriter(target,engine='xlsxwriter',datetime_format='yyyy-mm-dd hh:mm:ss') as writer:
        workbook=writer.book
        hdr=workbook.add_format({'bold':True,'font_color':'#FFFFFF','bg_color':'#163149',
                                 'text_wrap':True,'valign':'vcenter','bottom':1,'bottom_color':'#24BFA7'})
        num=workbook.add_format({'num_format':'0.000000'})
        info=workbook.add_format({'font_color':'#50657F','italic':True})
        titles={'snapshots':'Measurements','events':'Events','collector_log':'Diagnostics',
                'experiment_sessions':'Sessions','reference_readings':'References','ground_truth':'Alarm_Labels','http_motor_commands':'Motor_HTTP'}
        for name,df in tables.items():
            sheet_name=titles[name]
            # Excel supports up to 1,048,576 rows per sheet; oldest records remain in SQLite.
            df=df.tail(1_048_575)
            clean=df.copy()
            for col in clean.columns:
                if clean[col].dtype=='object':clean[col]=clean[col].map(lambda v:
                    "'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v)
            clean.to_excel(writer,sheet_name=sheet_name,index=False)
            ws=writer.sheets[sheet_name]
            ws.freeze_panes(1,0)
            ws.set_row(0,29,hdr)
            ws.autofilter(0,0,max(1,len(clean)),max(0,len(clean.columns)-1)) if len(clean.columns) else None
            for j,col in enumerate(clean.columns):
                width=min(36,max(14,len(col)+3))
                if 'utc' in col:width=31
                elif col in ('fault_reason','code','condition','notes','message'):width=33
                ws.set_column(j,j,width,num if pd.api.types.is_numeric_dtype(clean[col]) else None)
        summary=workbook.add_worksheet('Read_Me')
        summary.set_column('A:A',33)
        summary.set_column('B:B',72)
        summary.write('A1','O52 SMART ENERGY METER',hdr)
        summary.write_row('A3',['Data source','SQLite historical measurements; export on demand'])
        summary.write_row('A4',['Timestamp','Host received_utc (UTC), not ESP32 event timestamp'])
        summary.write_row('A5',['Power','Measured low-voltage load input only (LED and motor channels)'])
        summary.write_row('A6',['Energy','Accumulated on ESP32, resets when firmware restarts'])
        summary.write_row('A7',['Event availability','HTTP /events provides retained device events; ring loss is separately logged'])
        summary.write_row('A8',['Archive rule','Database is the authoritative permanent store, workbook is a mirror'])
        summary.write_row('A10',['Total measurement rows',len(tables['snapshots'])])
        summary.write_row('A11',['Total recorded events',len(tables['events'])])
    return target.getvalue()


def export_to_file(db_path: Path,output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True,exist_ok=True)
    b=workbook_bytes(read_tables(db_path))
    with tempfile.NamedTemporaryFile(dir=str(output_path.parent),suffix='.tmp',delete=False) as h:
        h.write(b);tmp=Path(h.name)
    try:os.replace(tmp,output_path)
    finally:tmp.unlink(missing_ok=True)
    return output_path


def chart_png(frame: pd.DataFrame,series: list[str],title: str,unit: str) -> bytes:
    """High-resolution PNG; no browser dependency (works without Kaleido/Chrome)."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(12,5.5),dpi=150)
    try:
        if not frame.empty:
            x=pd.to_datetime(frame['received_utc'],utc=True,errors='coerce')
            for key in series:
                if key in frame:
                    y=pd.to_numeric(frame[key],errors='coerce')
                    ax.plot(x,y,label=key.replace('_',' '),linewidth=1.8)
        ax.set_title(title,loc='left',fontsize=16,fontweight='bold',pad=12)
        ax.set_ylabel(unit);ax.set_xlabel('Received UTC')
        ax.grid(alpha=.25)
        handles, labels = ax.get_legend_handles_labels()
        if handles: ax.legend(loc='best')
        fig.autofmt_xdate()
        fig.tight_layout()
        buffer=io.BytesIO()
        fig.savefig(buffer,format='png',dpi=160,bbox_inches='tight')
        return buffer.getvalue()
    finally:plt.close(fig)
