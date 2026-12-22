import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"python"))
from o52_core import connect,init_db,save_snapshot,save_events,collect_once


def fake_sample(boot=10,t=500,seq=3):
    channel=lambda v,i,p,e: {"voltage_v":v,"current_ma":i,"power_w":p,"energy_wh":e,"valid":True}
    return {"schema_version":1,"boot_id":boot,"uptime_ms":t,"event_seq":seq,
            "led":channel(5.0,7.0,.035,.01),"motor":channel(4.3,350,1.505,.1),
            "led_groups":[True,False,False],"led_count":1,"motor_running":True,"pwm":120,
            "fault_locked":False,"fault_reason":"NONE","wifi_rssi_dbm":-56,
            "total_load_power_w":1.540,"total_load_energy_wh":.11}


def test_unique_snapshots(tmp_path):
    with connect(tmp_path/"test.db") as db:
        init_db(db)
        assert save_snapshot(db,fake_sample())
        assert not save_snapshot(db,fake_sample())
        assert db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]==1


def test_events_dedupe_and_latency(tmp_path):
    ev={"boot_id":10,"latest_seq":2,"events":[
        {"seq":1,"uptime_ms":100,"code":"BOOT","software_shutdown_us":0},
        {"seq":2,"uptime_ms":150,"code":"LED_POLICY_LIMIT","software_shutdown_us":23}
    ]}
    with connect(tmp_path/"test.db") as db:
        init_db(db)
        assert save_events(db,ev)==2
        assert save_events(db,ev)==0
        assert db.execute("SELECT software_shutdown_us FROM events WHERE seq=2").fetchone()[0]==23


def test_boot_reset_and_resume(tmp_path):
    class API:
        def __init__(self):self.boot=10;self.seq=2
        def data(self):return fake_sample(self.boot,500,self.seq)
        def events(self,after):
            return {"boot_id":self.boot,"oldest_seq":1,"latest_seq":self.seq,"gap":False,
                    "events":[{"seq":i,"uptime_ms":i*100,"code":"BOOT","software_shutdown_us":0}
                              for i in range(after+1,self.seq+1)]}
    api=API()
    with connect(tmp_path/"test.db") as db:
        init_db(db)
        assert collect_once(api,db)['events_new']==2
        assert collect_once(api,db)['events_new']==0
        api.boot=11;api.seq=1
        assert collect_once(api,db)['events_new']==1
        assert db.execute("SELECT COUNT(*) FROM events").fetchone()[0]==3


def test_event_gap_logged(tmp_path):
    class API:
        def data(self):return fake_sample(seq=100)
        def events(self,after):
            return {"boot_id":10,"oldest_seq":5,"latest_seq":100,"gap":True,"events":[]}
    with connect(tmp_path/"test.db") as db:
        init_db(db)
        d=collect_once(API(),db)
        assert d['event_gap']
        assert db.execute("SELECT COUNT(*) FROM collector_log WHERE kind='EVENT_GAP'").fetchone()[0]==1


def test_address_normalization():
    from o52_core import normalize_address
    assert normalize_address('192.168.1.191') == 'http://192.168.1.191'
    assert normalize_address('http://192.168.1.191/') == 'http://192.168.1.191'
    assert normalize_address('192.168.1.191:8080') == 'http://192.168.1.191:8080'
    import pytest
    for bad in ['','192.168.1.999','192.168.1.191/data','http://192.168.1.191:70000']:
        with pytest.raises(ValueError): normalize_address(bad)


def test_settings_template_and_save(tmp_path, monkeypatch):
    import o52_core
    import json
    config_dir=tmp_path/'config'
    config_dir.mkdir()
    (config_dir/'config.example.json').write_text(json.dumps({'esp32_url':'http://192.168.1.191',
       'api_key':'demo_valid_key_12345','database_path':'data/test.db'}),encoding='utf-8')
    monkeypatch.setattr(o52_core,'ROOT',tmp_path)
    first=o52_core.load_config()
    assert first['esp32_url']=='http://192.168.1.191'
    saved=o52_core.save_connection('192.168.0.25:8080','new_test_key_12345')
    assert saved['esp32_url']=='http://192.168.0.25:8080'
    assert saved['api_key']=='new_test_key_12345'
    assert o52_core.load_config()['esp32_url']=='http://192.168.0.25:8080'
