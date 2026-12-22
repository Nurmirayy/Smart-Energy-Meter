"""Direct STOP independent of Streamlit, useful to isolate UI latency.
Run from project root: .\.venv\Scripts\python.exe python\http_stop_cli.py
"""
from __future__ import annotations
from o52_core import load_config
from http_motor_fast import send_motor_fast
if __name__=='__main__':
    result=send_motor_fast(load_config(),'stop')
    print('HTTP STOP ACK: %.2f ms'%result['elapsed_ms'])
    print(result['response'])
