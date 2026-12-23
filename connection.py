"""Desktop-only session display and an allowlisted, local diagnostic snapshot."""
from pathlib import Path
import os
import re
import tempfile
import time

TUN=Path('/sys/class/net/tun0')
STATES={'online':'Connected','checking':'Checking connection','error':'Unconfirmed',
        'offline':'Disconnected','external':'Managed elsewhere','login':'Sign-in required',
        'install':'Setup required'}


def protection(info):
    if info.get('guard') is True:
        return 'Active'
    if info.get('guard') is False and not info.get('guard_unverified'):
        return 'Off'
    return 'Unverified'


def size(value):
    for unit in ('B','KiB','MiB','GiB','TiB','PiB','EiB'):
        if value<1024:
            return f'{value} B' if unit=='B' else f'{value:.1f} {unit}'
        value/=1024
    return '—'


def stats(info):
    """Only sample the interface identified by the current managed session."""
    unknown=('—','—','—')
    if info.get('mode')!='online':
        return unknown
    try:
        index,ticks=info['tunnel']
        if (TUN/'ifindex').read_text().strip()!=index:
            return unknown
        start=int(ticks)/os.sysconf('SC_CLK_TCK')
        elapsed=int(time.clock_gettime(time.CLOCK_BOOTTIME)-start)
        if elapsed<0 or start<=0:
            return unknown
        hours,remainder=divmod(elapsed,3600)
        minutes,seconds=divmod(remainder,60)
        duration=f'{hours:02}:{minutes:02}:{seconds:02}'
        rx,tx=(int((TUN/'statistics'/name).read_text()) for name in ('rx_bytes','tx_bytes'))
        if (TUN/'ifindex').read_text().strip()!=index or min(rx,tx)<0:
            return unknown
        return duration,size(rx),size(tx)
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        return unknown


def report(info,version):
    """Serialize only fixed labels. Never interpolate CLI output or preferences."""
    release=version if re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version) else 'Development'
    mode=info.get('mode')
    state=STATES.get(mode,'Unknown')
    probe='Verified' if mode=='online' and info.get('ip') else 'Unconfirmed'
    counters='Available' if stats(info)[1]!='—' else 'Unavailable'
    return (f'AdGuard VPN Manager {release}\n'
            f'Connection: {state}\n'
            f'Kill switch: {protection(info)}\n'
            f'Tunnel IPv4 check: {probe}\n'
            f'Tunnel counters: {counters}\n')


def write_private(path,text):
    """Replace atomically without following a pre-existing symlink or copying its mode."""
    out=tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False)
    try:
        with out:
            out.write(text)
        os.replace(out.name,path)
    except OSError:
        Path(out.name).unlink(missing_ok=True)
        raise
