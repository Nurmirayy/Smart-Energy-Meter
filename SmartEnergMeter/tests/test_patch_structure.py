"""Small static checks for this UI-only patch; does not send motor commands."""
from pathlib import Path
import ast
p=Path(__file__).resolve().parents[1]/'python'/'app.py'
s=p.read_text(encoding='utf-8')
ast.parse(s)
assert s.index('start_col, stop_col = st.columns') < s.index('def refreshed_motor_diagnostics')
assert 'RFID_ACCESS_DENIED' in s
assert 'Tamam — bildirimi kapat' in s
assert 'o52_motor_pending' in s
print('UI static patch checks passed')
