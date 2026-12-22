"""Non-actuating LAN smoke test. Never starts/stops a motor."""
from o52_core import load_config,DeviceAPI
from ip_finder import valid_o52_packet

def main():
    c=load_config()
    api=DeviceAPI(c)
    print('ESP32:',c['esp32_url'])
    cap=api.capabilities()
    print('Firmware:',cap['project'])
    assert api.verify_motor_key(), 'API key not accepted'
    print('Motor API key: accepted (motor NOT activated)')
    pkt=api.data()
    assert valid_o52_packet(pkt)
    print('LED:',pkt['led'])
    print('Motor:',pkt['motor'])
    print('Fault:',pkt['fault_locked'],pkt['fault_reason'])
    ev=api.events(0)
    print('Event endpoint: boot',ev['boot_id'],'seq',ev['latest_seq'],'retained',len(ev['events']))
    print('HTTP O52 FULL CONTRACT CHECK: SUCCESS')

if __name__=='__main__':main()
