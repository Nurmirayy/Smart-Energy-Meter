"""On-demand, LAN-only ESP32 discovery (no COM port access and no guessed successes)."""
from __future__ import annotations
import concurrent.futures
import ipaddress
import platform
import re
import subprocess
import time
from urllib.parse import urlsplit
import requests


def local_subnets(max_subnets: int = 3) -> list[ipaddress.IPv4Network]:
    """Get local interface IPv4 networks via ipconfig; limit scanning to /24 for safety."""
    nets: set[ipaddress.IPv4Network] = set()
    if platform.system() == 'Windows':
        try:
            output = subprocess.run(['ipconfig'],capture_output=True,text=True,
                                    encoding='utf-8',errors='replace',timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            output = ''
        ip = None
        for line in output.splitlines():
            if re.search(r'IPv4[^:]*:',line,re.I):
                m=re.search(r'(\d{1,3}(?:\.\d{1,3}){3})',line.split(':',1)[-1])
                ip=m.group(1) if m else None
            elif re.search(r'(Subnet Mask|Alt [Aa]ğ Maskesi|Alt A[gğ] Maskesi)',line,re.I):
                m=re.search(r'(\d{1,3}(?:\.\d{1,3}){3})',line.split(':',1)[-1])
                if m and ip:
                    try:
                        n=ipaddress.IPv4Network(f'{ip}/{m.group(1)}',strict=False)
                        if n.is_private and not n.network_address.is_loopback and not n.network_address.is_link_local:
                            # Keep scan bounded and within the actual configured network.
                            n24=ipaddress.IPv4Network(f'{ip}/24',strict=False)
                            if n24.subnet_of(n):nets.add(n24)
                    except ValueError:pass
                ip=None
    else:
        try:
            output=subprocess.run(['ip','-o','-4','addr','show'],capture_output=True,
                                  text=True,timeout=5).stdout
            for match in re.finditer(r'inet (\d{1,3}(?:\.\d{1,3}){3})/(\d+)',output):
                try:
                    n=ipaddress.IPv4Network(f'{match.group(1)}/{match.group(2)}',strict=False)
                    n24=ipaddress.IPv4Network(f'{match.group(1)}/24',strict=False)
                    if n.is_private and n24.subnet_of(n):nets.add(n24)
                except ValueError:pass
        except (OSError,subprocess.TimeoutExpired):pass
    # Prefer ordinary home/office networks; VMs / VPNs also possible.
    return sorted(nets,key=lambda n:(0 if str(n).startswith('192.168.') else 1,
                                      0 if str(n).startswith('10.') else 1,str(n)))[:max_subnets]


def valid_o52_packet(p: object) -> bool:
    """Check identity/structure, not merely a port 80 banner."""
    if not isinstance(p,dict) or p.get('schema_version')!=1:return False
    if not isinstance(p.get('boot_id'),int) or not isinstance(p.get('uptime_ms'),int):return False
    if not isinstance(p.get('led'),dict) or not isinstance(p.get('motor'),dict):return False
    for channel in ('led','motor'):
        if not all(k in p[channel] and isinstance(p[channel][k],(int,float))
                   for k in ('voltage_v','current_ma','power_w','energy_wh')):return False
    return isinstance(p.get('led_groups'),list) and len(p['led_groups'])==3 and 'motor_running' in p


def probe(ip: str, timeout: float = 0.7) -> dict | None:
    try:
        response=requests.get(f'http://{ip}/data',timeout=timeout,
                              headers={'Accept':'application/json'},proxies={'http':None,'https':None})
        if response.status_code!=200:return None
        p=response.json()
        if not valid_o52_packet(p):return None
        cap=requests.get(f'http://{ip}/capabilities',timeout=timeout,
                         headers={'Accept':'application/json'},proxies={'http':None,'https':None})
        if cap.status_code!=200 or cap.json().get('project')!='O52_HTTP_FINAL':return None
        return {'ip':ip,'url':f'http://{ip}',
                'led_v':float(p['led']['voltage_v']),
                'motor_v':float(p['motor']['voltage_v']),
                'boot_id':int(p['boot_id'])}
    except (requests.RequestException,ValueError,TypeError,KeyError):return None


def find_devices(networks: list[ipaddress.IPv4Network] | None = None,
                 timeout: float = 0.65,max_workers: int = 64) -> dict:
    networks = local_subnets() if networks is None else networks
    addresses=[]
    for net in networks:
        if net.num_addresses>256:
            raise ValueError('Only bounded /24 or smaller LAN scans are permitted')
        addresses.extend(str(i) for i in net.hosts())
    addresses=list(dict.fromkeys(addresses))[:768]
    start=time.perf_counter()
    found=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers,64)) as pool:
        futures=[pool.submit(probe,ip,timeout) for ip in addresses]
        for fut in concurrent.futures.as_completed(futures):
            result=fut.result()
            if result:found.append(result)
    found.sort(key=lambda x:tuple(int(k) for k in x['ip'].split('.')))
    return {'networks':[str(n) for n in networks], 'checked':len(addresses),
            'devices':found,'elapsed_seconds':round(time.perf_counter()-start,2)}
