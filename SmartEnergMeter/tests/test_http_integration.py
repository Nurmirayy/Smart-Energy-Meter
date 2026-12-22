"""Local, fake-device contract tests. Not a substitute for Arduino hardware validation."""
from pathlib import Path
from unittest.mock import Mock, patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from o52_core import DeviceAPI, collect_once, init_db, connect, create_motor_log, record_motor_http
from date_reports import utc_bounds
from datetime import date
from exports import read_tables,workbook_bytes


def test_http_capabilities_and_reject_old_firmware():
    a=DeviceAPI({'esp32_url':'http://127.0.0.1','api_key':'1234567890abcdef','request_timeout_seconds':1})
    good=Mock(status_code=200)
    good.json.return_value={'project':'O52_HTTP_FINAL','http_motor':True}
    with patch.object(a.session,'get',return_value=good) as request:
        assert a.capabilities()['http_motor']
        assert request.call_args.args[0].endswith('/capabilities')
    good.json.return_value={'project':'OLD_LEGACY'}
    with patch.object(a.session,'get',return_value=good):
        import pytest
        with pytest.raises(ValueError):a.capabilities()


def test_paged_events_without_dropping_between_pages(tmp_path):
    class Paged:
        def data(self):
            c=lambda:{'voltage_v':5.,'current_ma':1.,'power_w':0.005,'energy_wh':0.1,'valid':True}
            return {'schema_version':1,'boot_id':345,'uptime_ms':8000,'event_seq':39,'led':c(),'motor':c(),
                    'led_groups':[False,False,False],'led_count':0,'motor_running':False,
                    'pwm':0,'fault_locked':False,'fault_reason':'NONE','wifi_rssi_dbm':-50,
                    'total_load_power_w':0.01,'total_load_energy_wh':0.2}
        def events(self,after):
            rows=[{'seq':i,'uptime_ms':i*100,'code':'BUTTON_1_TIMER_REFRESH'}
                  for i in range(after+1,min(after+16,39)+1)]
            return {'boot_id':345,'latest_seq':39,'oldest_seq':1,'gap':False,'events':rows}
    p=Paged()
    with connect(tmp_path/'o52.db') as db:
        init_db(db)
        assert collect_once(p,db)['events_new']==39
        assert collect_once(p,db)['events_new']==0
        assert db.execute('select count(*) from events').fetchone()[0]==39
        create_motor_log(db)
        record_motor_http(db,'start',5,120,'ACCEPTED','mock')
        contents=workbook_bytes(read_tables(tmp_path/'o52.db'))
        assert contents[:2]==b'PK'


def test_local_date_range_is_turkey_to_utc():
    a,b=utc_bounds(date(2026,12,13),date(2026,12,13))
    assert a.startswith('2026-12-12T21:00')
    assert b.startswith('2026-12-13T21:00')
