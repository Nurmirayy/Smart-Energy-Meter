import io
import sys
from pathlib import Path
from unittest.mock import patch,Mock
import ipaddress
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from ip_finder import valid_o52_packet,probe,find_devices
from exports import workbook_bytes,read_tables,chart_png
from o52_core import connect,init_db,collect_once
from o52_core import create_motor_log, record_motor_http, DeviceAPI


def good():
    c=lambda x:{'voltage_v':5.,'current_ma':x,'power_w':x*.005,'energy_wh':.01,'valid':True}
    return {'schema_version':1,'boot_id':1711,'uptime_ms':4000,'event_seq':0,
            'led':c(12),'motor':c(0),'led_groups':[True,False,False],
            'led_count':1,'motor_running':False,'pwm':0,'fault_locked':False,
            'fault_reason':'NONE','wifi_rssi_dbm':-60,'total_load_power_w':.06,'total_load_energy_wh':.02}


def test_probe_checks_real_o52_json():
    assert valid_o52_packet(good())
    assert not valid_o52_packet({'led':{},'motor':{}})
    response=Mock(status_code=200)
    response.json.return_value=good()
    caps=Mock(status_code=200)
    caps.json.return_value={'project':'O52_HTTP_FINAL','http_motor':True}
    with patch('ip_finder.requests.get',side_effect=[response,caps]):
        assert probe('192.168.1.3')['ip']=='192.168.1.3'
    response.json.return_value={'not_an_o52':True}
    with patch('ip_finder.requests.get',return_value=response):
        assert probe('192.168.1.4') is None


def test_scanner_bounded_subnet():
    with patch('ip_finder.probe',side_effect=lambda ip,timeout:{'ip':ip} if ip.endswith('.2') else None):
        result=find_devices([ipaddress.IPv4Network('192.168.1.0/30')],max_workers=2)
    assert result['checked']==2
    assert result['devices']==[{'ip':'192.168.1.2'}]


def test_http_event_ingestion_and_excel(tmp_path):
    class API:
        def data(self):
            d=good(); d['event_seq']=2;return d
        def events(self,after):
            return {'boot_id':1711,'oldest_seq':1,'latest_seq':2,'gap':False,
                    'events':[{'seq':n,'uptime_ms':n*300,'code':'BOOT'} for n in range(after+1,3)]}
    with connect(tmp_path/'db.sqlite') as db:
        init_db(db)
        assert collect_once(API(),db)['events_new']==2
        assert collect_once(API(),db)['events_new']==0
        assert db.execute('SELECT count(*) FROM snapshots').fetchone()[0]==1
        tables=read_tables(tmp_path/'db.sqlite')
        workbook=workbook_bytes(tables)
        assert workbook[:2]==b'PK'
        assert len(chart_png(tables['snapshots'],['led_power_w'],'Power','W'))>1000


def test_http_motor_command_log(tmp_path):
    with connect(tmp_path/'db.sqlite') as db:
        init_db(db)
        create_motor_log(db)
        record_motor_http(db,'start',5,120,'ACCEPTED',"ok")
        record_motor_http(db,'stop',None,None,'ACCEPTED',"stopped")
        assert db.execute('SELECT COUNT(*) FROM http_motor_commands').fetchone()[0] == 2


def test_http_motor_request_payload_and_auth():
    cfg={'esp32_url':'http://192.168.1.158','api_key':'abcde123456789012345','request_timeout_seconds':1}
    device=DeviceAPI(cfg)
    resp=Mock(ok=True,status_code=200)
    resp.json.return_value={'ok':True,'status':'RUNNING','pwm':150,'duration_s':10}
    with patch.object(device.session,'post',return_value=resp) as post:
        result=device.motor_command('start',150,10)
    assert result['pwm']==150
    args,kwargs=post.call_args
    assert args[0]=='http://192.168.1.158/motor'
    assert kwargs['data']=={'action':'start','pwm':'150','duration_s':'10'}
    assert kwargs['headers']['X-API-Key']=='abcde123456789012345'


def test_http_motor_range_protection():
    import pytest
    device=DeviceAPI({'esp32_url':'http://192.168.1.158','api_key':'abcde123456789012345','request_timeout_seconds':1})
    for duration,pwm in [(2,120),(21,120),(3,100),(3,200)]:
        with pytest.raises(ValueError):device.motor_command('start',pwm,duration)
