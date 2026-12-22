from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'python'))
import http_motor_fast as f

CFG={'esp32_url':'http://192.168.1.158','api_key':'x'*20}
class Response:
    status_code=200
    ok=True
    def json(self):return {'ok':True,'running':False}
class Session:
    trust_env=True
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def post(self,url,**kw):
        assert url=='http://192.168.1.158/motor'
        assert kw['headers']['X-API-Key']==CFG['api_key']
        assert kw['timeout']==(.35,1.25)
        assert kw['data']['action']=='stop'
        return Response()

def test_stop():
    with patch.object(f.requests,'Session',return_value=Session()):
        v=f.send_motor_fast(CFG,'stop')
        assert v['response']['ok'] and v['elapsed_ms']>=0

def test_start_validation():
    try:f.send_motor_fast(CFG,'start',pwm=250)
    except ValueError:pass
    else:raise AssertionError('invalid PWM accepted')
