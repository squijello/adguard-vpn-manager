#!/usr/bin/python3 -I
"""Privileged operations. Arguments are validated even when invoked from the GUI."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
import hashlib
import select
import stat
import fcntl
import json
import ipaddress
import pwd
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
import tempfile

ROOT = Path('/var/lib/avm')
if __name__ == '__main__':
    sys.path.insert(0, '/usr/lib/avm')
import locations
import recovery
import threading
import guard_events
import route_guard
import vpn_profile
import cli_settings
from cli_trust import CLI, trusted_path, check_cli, secure_cli
TABLE = 'inet avm_guard'
UNIT = 'avm-tunnel.service'
# The privileged helper runs as root. AdGuard's installer checks USER under set -u.
ENV = dict(USER='root', LOGNAME='root', PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME=str(ROOT),
           XDG_DATA_HOME=str(ROOT / '.local/share'), LC_ALL='C.UTF-8')
INSTALL = 'https://raw.githubusercontent.com/AdguardTeam/AdGuardVPNCLI/ec31dc136b755184ec84c3adcd7ec58aa70d6fe0/scripts/release/install.sh'


INSTALL_SHA256 = '66a1e4729697e89f84bf699818215365fbe17862c7e961282143ce59d160afe9'


def secure_profile():
    """Only touch known manager paths. Never follow links or visit user homes."""
    os.umask(0o077)
    ROOT.mkdir(mode=0o700,exist_ok=True)
    folder = ROOT
    for name in ('', '.local', 'share', 'adguardvpn-cli'):
        folder = folder / name
        try:
            st = folder.lstat()
        except FileNotFoundError:
            return
        if st.st_uid != 0 or not stat.S_ISDIR(st.st_mode):
            raise RuntimeError(f'Unsafe manager directory: {folder}')
        if stat.S_IMODE(st.st_mode) != 0o700:
            folder.chmod(0o700)
    for name in ('adguardvpn-cli.conf', 'app.log', 'tunnel.log', 'vpn.pid',
                 'cache_selector.dat', 'cache_selector_config.dat'):
        file = folder / name
        try:
            st = file.lstat()
        except FileNotFoundError:
            continue
        if st.st_uid != 0 or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise RuntimeError(f'Unsafe manager file: {file}')
        if stat.S_IMODE(st.st_mode) != 0o600:
            file.chmod(0o600)


def install_cli():
    trusted_path(Path(CLI).parent)
    trusted_path(Path('/opt'))
    if Path('/opt/adguardvpn_cli').exists() or Path('/opt/adguardvpn_cli').is_symlink():
        raise RuntimeError('An existing /opt/adguardvpn_cli installation needs administrator review.')
    script = sp.run(['curl','-q','-fsS','--proto','=https',INSTALL],env=ENV,
                    capture_output=True,timeout=30,check=True).stdout
    if hashlib.sha256(script).hexdigest() != INSTALL_SHA256:
        raise RuntimeError('Installer checksum mismatch. Nothing was executed.')
    run('sh','-s','--','-v','-o','/usr/local/bin','-a','y',data=script.decode(),timeout=180,umask=0o022)
    check_cli()


def run(*args, check=True, data=None, timeout=25, merge=False, umask=-1):
    if args[0] == CLI and args[1:] in vpn_profile.READ_STEPS:
        return cli_settings.read(args[1:], timeout, ROOT, ENV, check_cli, try_lock)
    if args[0] == CLI:
        check_cli()
    p = sp.run(args, input=data, stdout=sp.PIPE, stderr=sp.STDOUT if merge else sp.PIPE, text=True, env=ENV, timeout=timeout, umask=umask)
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout or f'{args[0]} failed').strip()[-500:])
    return p.stdout.strip()


def location(value):
    if not locations.valid(value):
        raise ValueError('Choose a valid VPN location.')
    return value


def tailscale_service():
    status=run('systemctl','show','tailscaled.service','-p','ActiveState','-p','ControlGroup',
               check=False,timeout=3)
    fields=dict(line.split('=',1) for line in status.splitlines() if '=' in line)
    if fields.get('ActiveState')!='active':
        return '',0
    group=fields.get('ControlGroup','').lstrip('/')
    if not re.fullmatch(r'(?:[\w.@-]+\.slice/)+tailscaled\.service',group):
        return '',0
    try:
        return group,(Path('/sys/fs/cgroup')/group).stat().st_ino
    except FileNotFoundError:
        return '',0


def tail_rules(group,inode):
    if not group:
        return ['oifname "tailscale0" drop comment "avm-ts-0"']
    if not re.fullmatch(r'(?:[\w.@-]+\.slice/)+tailscaled\.service',group):
        raise ValueError('Unexpected Tailscale service path')
    depth=group.count('/')+1
    return [f'oifname "tailscale0" accept comment "avm-ts-{int(inode)}"',
            f'socket cgroupv2 level {depth} "{group}" accept']


def dhcp_clients():
    # Zorin's NetworkManager runs as root. networkd uses its own service UID.
    try:
        uid=pwd.getpwnam('systemd-network').pw_uid
    except KeyError:
        return '0'
    return f'{{ 0, {uid} }}' if uid else '0'


def rules(tailscale,lan='on',ts='auto',inode=0):
    if lan not in ('on','off') or ts not in ('auto','off'):
        raise ValueError('Invalid kill-switch exceptions')
    # Transport offsets include the eight-byte UDP header. BOOTREQUEST is
    # payload byte 0 and the DHCP cookie starts at payload byte 236.
    clients=dhcp_clients()
    chain=''
    overlay='oifname "tailscale0" drop'
    if ts=='auto':
        body='\n  '.join(tail_rules(tailscale,inode))
        chain='chain ts_auto {\n  '+body+'\n }'
        overlay='jump ts_auto'
    local='' if lan=='off' else """
  ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16, 224.0.0.0/4 } accept
  ip6 daddr { fc00::/7, fe80::/10, ff00::/8 } accept"""
    return f"""table {TABLE} {{
 {chain}
 chain output {{
  type filter hook output priority -50; policy drop;
  oifname {{ "lo", "tun0" }} accept comment "avm-lan-{lan}"
  socket cgroupv2 level 1 "avm.slice" accept
  {overlay}
  {local}
  meta nfproto ipv4 udp sport 68 udp dport 67 meta skuid {clients} @th,64,8 1 @th,1952,32 0x63825363 ip daddr 255.255.255.255 accept
  meta nfproto ipv4 udp sport 68 udp dport 67 meta skuid {clients} @th,64,8 1 @th,1952,32 0x63825363 oiftype ether ip saddr != 0.0.0.0 ip daddr != 224.0.0.0/4 accept
  ip6 daddr {{ ff02::1:2, fe80::/10 }} udp sport 546 udp dport 547 meta skuid {clients} @th,64,8 {{ 1, 3, 4, 5, 6, 8, 9, 11 }} accept
  ip6 hoplimit 255 icmpv6 code 0 icmpv6 type nd-router-solicit ip6 daddr ff02::2 accept
  ip6 hoplimit 255 icmpv6 code 0 icmpv6 type nd-neighbor-solicit ip6 daddr ff02::1:ff00:0/104 accept
  ip6 hoplimit 255 icmpv6 code 0 icmpv6 type nd-neighbor-advert ip6 daddr ff02::1 accept
  oiftype ether ip6 hoplimit 255 ip6 nexthdr ipv6-icmp icmpv6 code 0 icmpv6 type {{ nd-neighbor-solicit, nd-neighbor-advert }} ip6 daddr != ff00::/8 ip6 length {{ 24, 32 }} accept
 }}
}}
"""


def network_state(data,refresh=False):
    # A released cgroup can be replaced under the same path. Compare inodes.
    comments={rule.get('comment','') for entry in data['nftables']
              for rule in [entry.get('rule',{})] if rule.get('chain') in ('output','ts_auto')}
    lan=next((v for v in ('on','off') if 'avm-lan-'+v in comments),None)
    if not lan:
        return {}  # Leave older guards alone until the user reapplies settings.
    marker=next((v for v in comments if re.fullmatch('avm-ts-[0-9]+',v)),None)
    if refresh and marker:
        group,inode=tailscale_service()
        if marker!=f'avm-ts-{inode}':
            if armed():
                secondary(lan,group,inode,apply=True)
            chain=f'{TABLE} ts_auto'
            batch=[f'flush chain {chain}']
            batch.extend(f'add rule {chain} {line}' for line in tail_rules(group,inode))
            run('nft','-f','-',data='\n'.join(batch)+'\n')
    return dict(lan=lan,tailscale='auto' if marker else 'off')


def has_guard_table(tables=None):
    if tables is None:
        tables = run('nft', 'list', 'tables').splitlines()
    return 'table '+TABLE in tables


def guard_options():
    runtime()
    lan,ts=json.loads((RUNTIME/'guard.json').read_text())
    if lan not in ('on','off') or ts not in ('auto','off'):
        raise ValueError('Invalid saved guard options')
    return dict(lan=lan,tailscale=ts)


def save_guard_options(lan,ts):
    runtime()
    with tempfile.NamedTemporaryFile(mode='w',dir=RUNTIME,delete=False) as out:
        json.dump([lan,ts],out)
    os.replace(out.name,RUNTIME/'guard.json')


@lru_cache(maxsize=8)
def reference_table(policy):
    # Let the same kernel and nft version render ranges, cgroups and priorities.
    # Never stage the reference on the host. The shell program is constant.
    return run('unshare','--net','/bin/sh','-ec',
               'nft -f - && nft -nn list table inet avm_guard',data=policy)


def canonical_table(text):
    # nft may enumerate this anonymous ifname set in either order.
    # Normalize only the trusted pair of service UIDs, never arbitrary rules.
    clients=dhcp_clients()
    if clients!='0':
        uid=clients.split(', ')[1].split()[0]
        text=text.replace('skuid { '+uid+', 0 }','skuid '+clients)
    return text.replace('oifname { "tun0", "lo" }','oifname { "lo", "tun0" }')


def secondary(lan,group,inode,apply=False,repair=False):
    clients=tuple(int(uid) for uid in re.findall(r'\d+',dhcp_clients()))
    return route_guard.check(run,lan,group,inode,clients,RUNTIME/'route.armed',apply=apply,repair=repair)


def apply_secondary(options):
    group,inode=tailscale_service() if options['tailscale']=='auto' else ('',0)
    secondary(options['lan'],group,inode,apply=True)


def guarded(tables=None,network=None,refresh=False,primary_only=False):
    if not has_guard_table(tables):
        return False
    try:
        options=guard_options()
        data=json.loads(run('nft','-j','list','table','inet','avm_guard'))
        active=any(chain.get('name')=='output' and chain.get('type')=='filter'
                   and chain.get('hook')=='output' and chain.get('policy')=='drop'
                   for entry in data['nftables'] for chain in [entry.get('chain',{})])
        if not active or network_state(data)!=options:
            return False
        if refresh:
            network_state(data,True)
        ts=options['tailscale']
        group,inode=tailscale_service() if ts=='auto' else ('',0)
        expected=reference_table(rules(group,options['lan'],ts,inode))
        live=run('nft','-nn','list','table','inet','avm_guard')
        if not expected or canonical_table(live)!=canonical_table(expected):
            return False
        if not primary_only and (not armed() or not secondary(options['lan'],group,inode)):
            return False
    except (OSError,RuntimeError,ValueError,KeyError,TypeError,AttributeError,sp.SubprocessError):
        return False
    if network is not None:
        network.update(options)
    return True


GUARD_SERVICE = 'avm-guard.service'


def armed():
    # Unlike guard.json (last options), this file only exists during protection.
    return (RUNTIME/'guard.armed').is_file()


@contextmanager
def guard_lock():
    # Independent of the CLI lock so recovery can run during a slow reconnect.
    runtime()
    with (RUNTIME/'guard.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def host_network():
    # A private network namespace must never start a watchdog in the host.
    return os.path.samefile('/proc/self/ns/net','/proc/1/ns/net')


def arm(restart=False):
    # Bind only the standard xtables lock into the watchdog's read-only filesystem.
    if host_network() and RUNTIME==Path('/run/avm'):
        os.close(os.open('/run/xtables.lock',os.O_CREAT|os.O_RDONLY|os.O_NOFOLLOW,0o600))
    (RUNTIME/'guard.armed').touch(mode=0o600)
    if host_network():
        run('systemctl','restart' if restart else 'start',GUARD_SERVICE)


def adopt_guard(upgrade=False):
    # Upgrades may find a live pre-1.4.9 session or stale options after disconnect.
    with guard_lock():
        if armed() or guarded(primary_only=True):
            arm(restart=True)
            try:
                apply_secondary(guard_options())
            except (OSError,RuntimeError,ValueError,sp.SubprocessError):
                # Do not break dpkg or remove the running primary on unsupported kernels.
                print('Secondary guard unavailable. Check VPN Manager before browsing.',file=sys.stderr)
                return
    if upgrade and host_network() and armed():
        # A retained firewall alone never grants reconnect permission. Keep
        # the slow network check outside the watchdog's firewall lock.
        try:
            with (ROOT/'lock').open('rb') as lock:
                if try_lock(lock) and armed() and guarded() and tunnel_key() and inspect()['mode']=='online':
                    set_recovery(True)
        except (OSError,RuntimeError,ValueError,sp.SubprocessError):
            print('Existing session not verified. Reconnect to enable recovery.',file=sys.stderr)


def install_guard(lan,ts,prefix):
    run('systemctl', 'start', 'avm.slice')
    group,inode=tailscale_service() if ts=='auto' else ('',0)
    run('nft','-f','-',data=prefix+rules(group,lan,ts,inode))


def guard(enable,lan='on',ts='auto'):
    with guard_lock():
        old = f'delete table {TABLE}\n' if has_guard_table() else ''
        if enable:
            install_guard(lan,ts,old)
            save_guard_options(lan,ts)
            if not guarded(primary_only=True):
                raise RuntimeError('Kill switch verification failed. Check firewall settings.')
            arm()
            apply_secondary(guard_options())
            if not guarded():
                raise RuntimeError('Route protection unverified. Connection cancelled.')
        else:
            route_guard.remove(run,RUNTIME/'route.armed')
            if old:
                run('nft','-f','-',data=old)
            set_recovery(False)
            (RUNTIME/'guard.armed').unlink(missing_ok=True)
            if host_network():
                run('systemctl','stop',GUARD_SERVICE)


def recover_guard():
    with guard_lock():
        if not armed() or has_guard_table():
            return
        opts=guard_options()
        # Exclusive creation in the same transaction protects a concurrent writer.
        install_guard(opts['lan'],opts['tailscale'],f'create table {TABLE}\n')
        if not guarded(primary_only=True):
            raise RuntimeError('Restored firewall could not be verified.')


def set_recovery(enabled):
    # A verified tunnel and an installed firewall are distinct. In particular,
    # failed connects and temporary edit guards never grant permission to retry.
    intent=RUNTIME/'reconnect'
    if enabled:
        intent.touch(mode=0o600)
    else:
        intent.unlink(missing_ok=True)


def uplinks():
    routes=json.loads(run('ip','-j','-4','route','show','default'))
    return sorted((r['dev'],r.get('gateway',''),r.get('prefsrc','')) for r in routes
                  if r.get('dev') not in (None,'tun0','tailscale0','lo')
                  and 'linkdown' not in r.get('flags',[]))


def recovery_health(check_path):
    # None means leave the session alone, e.g. another VPN owns the device.
    if not Path('/sys/class/net/tun0').exists():
        state=run('systemctl','is-active',UNIT,check=False)
        return False if state in ('active','failed') else None
    try:
        key=tunnel_key(require_route=False)
    except TunnelPending:
        return None
    if not key:
        return None
    if not routed():
        return False
    if check_path:
        try:
            public_ip()
        except (OSError,ValueError,RuntimeError,sp.SubprocessError):
            # A provider outage alone must not restart a functional tunnel.
            try:
                run('curl','-q','--interface','tun0','-4','-sS','--head',
                    '--max-time','6','--output','/dev/null','https://github.com/')
            except (OSError,RuntimeError,sp.SubprocessError):
                return False
    return True


def retry_tunnel(plan,stamp):
    # Observe without holding the control lock. A user disconnect takes priority.
    now=time.clock_gettime(time.CLOCK_BOOTTIME)
    if not plan.sample(now,uplinks()):
        return
    healthy=recovery_health(plan.check_path)
    if healthy is None:
        plan.failed_since=None
        return
    if not plan.due(now,healthy):
        return
    with (ROOT/'lock').open('rb') as lock, (ROOT/'command.lock').open('rb') as command:
        if not try_lock(lock) or not try_lock(command):
            return
        # Release the reservation immediately so Disconnect can queue behind us.
        fcntl.flock(command,fcntl.LOCK_UN)
        if not armed() or (RUNTIME/'reconnect').stat().st_mtime_ns!=stamp:
            return
        tables=run('nft','list','tables').splitlines()
        if 'table inet adguard_killswitch' in tables or not guarded(tables):
            return
        check_cli()
        location((ROOT/'city').read_text().strip())
        current=recovery_health(False)
        if uplinks()!=plan.network or current is None or (current and not plan.check_path):
            return
        plan.requested(now)
        # Queue under the lock. A subsequent stop cancels the job. Never hold
        # the user controls or the firewall repair loop during a CLI restart.
        run('systemctl','--no-block','restart',UNIT,timeout=5)


def recovery_loop():
    stamp=None
    while True:
        time.sleep(5)
        try:
            current=(RUNTIME/'reconnect').stat().st_mtime_ns
            if current!=stamp:
                plan=recovery.Retry()
                stamp=current
            retry_tunnel(plan,current)
        except FileNotFoundError:
            stamp=None
        except (OSError,ValueError,RuntimeError,sp.SubprocessError,KeyError,TypeError):
            # An uncertain observation is never permission to restart.
            continue


def repair_secondary():
    with guard_lock():
        if not armed() or not (RUNTIME/'route.armed').is_file():
            return
        options=guard_options()
        group,inode=tailscale_service() if options['tailscale']=='auto' else ('',0)
        if not guarded(primary_only=True):
            return
        if not secondary(options['lan'],group,inode,repair=True):
            raise RuntimeError('Secondary rules changed. Check protection.')


def guard_watch():
    if host_network():
        threading.Thread(target=recovery_loop,daemon=True).start()
    events=guard_events.Events()
    next_check=0
    while True:
        try:
            recover_guard()
            now=time.clock_gettime(time.CLOCK_BOOTTIME)
            if now>=next_check:
                next_check=now+15
                repair_secondary()
        except (OSError,ValueError,RuntimeError,TypeError,sp.SubprocessError):
            print('Firewall recovery failed. Check VPN Manager status.',file=sys.stderr,flush=True)
            time.sleep(4)
        if events.wait():
            print('Firewall table deletion notification received.',file=sys.stderr,flush=True)


def routed():
    return bool(re.search(r'\bdev tun0\b', run('ip','-4','route','get','1.1.1.1', check=False)))


class TunnelPending(RuntimeError):
    pass


class StatusTimeout(RuntimeError):
    pass


def tunnel_key(require_route=True):
    """Identify a live process in this unit and this instance of tun0."""
    index = Path('/sys/class/net/tun0/ifindex')
    if not index.exists() or run('systemctl','is-active',UNIT,check=False) != 'active':
        return None
    if require_route and not routed():
        raise TunnelPending('The manager IPv4 route is not on tun0.')
    group = Path('/sys/fs/cgroup/avm.slice') / UNIT / 'cgroup.procs'
    try:
        interface = index.read_text().strip()
        processes = group.read_text().split()
    except FileNotFoundError:
        raise TunnelPending('The VPN interface or service group disappeared.') from None
    for pid in processes:
        try:
            if Path('/proc',pid,'exe').samefile(CLI):
                return interface, pid
        except (FileNotFoundError, ProcessLookupError):
            continue
    raise TunnelPending('No live AdGuard process in the VPN service group.')


RUNTIME = Path('/run/avm')


def destination_args(city):
    return ['--fastest'] if city == locations.FASTEST else ['-l', location(city)]


def session(key):
    # /run resets at boot. Include process start ticks to guard against PID reuse.
    interface, pid = key
    start = Path('/proc',pid,'stat').read_text().rsplit(')',1)[1].split()[19]
    return [interface,pid,start]


def requested_location(command):
    """Read only an explicit destination from the running CLI's connect arguments."""
    args=command.rstrip(b'\0').split(b'\0')
    if (args[1:2]!=[b'connect'] or b'--fastest' in args or args.count(b'-l')!=1):
        return ''
    index=args.index(b'-l')+1
    if index>=len(args):
        return ''
    name=args[index].decode('utf-8',errors='replace')
    return name if locations.valid(name) and name!=locations.FASTEST else ''


def add_request(info,key):
    # Display only. Never infer connection health or confirmation from a request.
    if info.get('city'):
        return
    try:
        identity=session(key)
        proc=Path('/proc',key[1])
        if not (proc/'exe').samefile(CLI):
            return
        requested=requested_location((proc/'cmdline').read_bytes())
        if requested and session(key)==identity and tunnel_key()==key:
            info['requested_location']=requested
    except (OSError,ValueError,IndexError,TunnelPending):
        return


def cached_city(key,age_limit=None):
    try:
        record=json.loads((RUNTIME/'location.json').read_text())
        # Age triggers a refresh. Only the tunnel identity expires a confirmed city.
        age=time.clock_gettime(time.CLOCK_BOOTTIME)-record['time']
        if record['session']==session(key) and age>=0 and (age_limit is None or age<age_limit):
            return record['city']
    except (OSError,KeyError,ValueError,TypeError,IndexError):
        pass
    return ''


def runtime():
    RUNTIME.mkdir(mode=0o700,exist_ok=True)
    st=RUNTIME.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid or st.st_mode & 0o077:
        raise RuntimeError('Unsafe runtime directory.')


def lookup_city(key):
    runtime()
    with (RUNTIME/'location.lock').open('a') as lock:
        if not try_lock(lock):
            return None
        if tunnel_key()!=key:
            raise TunnelPending('Tunnel changed before location lookup.')
        identity=session(key)
        saved=cached_city(key,240)
        if saved:
            return saved
        result=cli_status(timeout=45)
        if result['mode']!='online' or tunnel_key()!=key or session(key)!=identity:
            raise TunnelPending('Tunnel changed during location lookup.')
        city=result['city']
        record=dict(session=identity,city=city,time=time.clock_gettime(time.CLOCK_BOOTTIME))
        with tempfile.NamedTemporaryFile(mode='w',dir=RUNTIME,delete=False) as out:
            json.dump(record,out)
        os.replace(out.name,RUNTIME/'location.json')
        return city


def prime_status_city():
    """Share the tray lookup without holding up a disconnect or location switch."""
    try:
        key=tunnel_key()
        if key is None or cached_city(key,240):
            return
        if lookup_city(key) is not None:
            return
        # Another monitor owns the lookup. Wait only for its result, never
        # queue a second slow CLI call. snapshot() checks the live tunnel again.
        deadline=time.monotonic()+45
        while time.monotonic()<deadline and not cached_city(key,240):
            with (RUNTIME/'location.lock').open('a') as lock:
                if try_lock(lock):
                    return
            time.sleep(.5)
            if tunnel_key()!=key:
                return
    except (OSError,RuntimeError,sp.SubprocessError,ValueError):
        # City metadata is optional. Never suppress errors from snapshot().
        return


def attach_stats(info,key):
    try:
        interface,_,ticks=session(key)
        info['tunnel']=[interface,ticks]
    except (OSError,ValueError,IndexError):
        pass  # Optional statistics never determine connectivity.


def inspect(cache=None):
    key=tunnel_key()
    if key is None:
        if cache is not None:
            # Only disconnected status carries the update offer. Avoid starting
            # another network check every eight seconds while the UI is idle.
            stamp=(ROOT/'command.lock').stat().st_mtime_ns if (ROOT/'command.lock').exists() else None
            if ('offline' in cache and cache['stamp']==stamp and
                    time.monotonic()<cache['until']):
                return cache['offline'].copy()
            cache.clear()
        state=cli_status()
        if state['mode']=='online':
            raise TunnelPending('Waiting for a verified manager tunnel.')
        if cache is not None and state['mode']=='offline':
            cache.update(offline=state.copy(),until=time.monotonic()+120,stamp=stamp)
        return state
    if cache is not None and cache.get('key')!=key:
        cache.clear()
        cache['key']=key
    # The watch loop probes outside the command lock. Standalone checks and
    # connect must verify the data path before returning online.
    if cache is not None:
        return dict(mode='checking',city='',update='')
    ip=public_ip()
    city=cached_city(key)
    if tunnel_key()!=key:
        raise TunnelPending('Tunnel changed during verification. Checking again.')
    info=dict(mode='online',city=city,update='',ip=ip)
    attach_stats(info,key)
    if not city:
        info['metadata']='unconfirmed'
        add_request(info,key)
    return info


def cli_status(timeout=25):
    if not Path(CLI).is_file():
        return {'mode':'install'}
    try:
        status = run(CLI, 'status', check=False, data='', merge=True, timeout=timeout)
    except sp.TimeoutExpired:
        raise StatusTimeout(f'AdGuard did not answer the status check within {timeout} seconds.') from None
    info = cli_settings.status_fields(status)
    if info['mode'] == 'checking':
        raise TunnelPending('AdGuard has not returned a final connection state.')
    if info['mode'] == 'online':
        if not routed():
            raise TunnelPending('AdGuard reports a connection, but the manager IPv4 route is not on tun0.')
        if run('systemctl','is-active',UNIT,check=False)!='active':
            raise TunnelPending('The manager tunnel service is not active yet.')
    return info


def guard_status(network,tables=None,refresh=False):
    if tables is None:
        tables = run('nft','list','tables').splitlines()
    active = guarded(tables,network,refresh=refresh)
    # Keep the control boolean unchanged, but distinguish a failed check from absence.
    if not active and (has_guard_table(tables) or armed() or (RUNTIME/'route.armed').is_file()):
        network['guard_unverified'] = True
    return active


def snapshot(cache=None):
    tables = run('nft', 'list', 'tables').splitlines()
    network={}
    active = guard_status(network,tables,refresh=cache is not None)
    legacy = 'table inet adguard_killswitch' in tables
    external = (Path('/sys/class/net/tun0').exists() and
                run('systemctl','is-active',UNIT,check=False) != 'active')
    if legacy or external:
        detail = ('Old VPN firewall detected. If you disabled its login service, restart to finish switching.' if legacy else 'Disconnect the other VPN using tun0 to continue.')
        return dict(mode='external', guard=active, error=detail+' VPN Manager is standing by.')
    if network.get('guard_unverified') and not Path('/sys/class/net/tun0').exists():
        return dict(mode='error',guard=False,guard_unverified=True,error='Kill switch unverified. Check the firewall before browsing.')
    if active and not Path('/sys/class/net/tun0').exists():
        detail=('VPN interrupted. Automatic recovery enabled.' if (RUNTIME/'reconnect').is_file()
                else 'Tunnel unavailable. Direct internet is blocked.')
        return dict(mode='error',guard=True,error=detail)
    return routing_status(dict(inspect(cache), guard=active, **network))


def public_ip():
    result=run('curl','-q','--interface','tun0','-4','-fsS','--max-time','10','https://api.ipify.org')
    return str(ipaddress.IPv4Address(result))


def profile_cli(*args, viewer=False):
    try:
        if viewer:
            return cli_settings.read(args, 45, ROOT, ENV, check_cli, try_lock, viewer=True)
        return run(CLI, *args, data='', timeout=45)
    except sp.TimeoutExpired:
        step = vpn_profile.READ_STEPS.get(args)
        message = f'AdGuard timed out reading {step}.' if step else 'AdGuard profile update timed out.'
        raise RuntimeError(message) from None
    except (OSError, RuntimeError, ValueError, sp.SubprocessError):
        step = vpn_profile.READ_STEPS.get(args)
        message = f'AdGuard could not read {step}.' if step else 'AdGuard profile update failed.'
        raise RuntimeError(message) from None


def read_profile(config=None, *, viewer=False):
    """Run only the four fixed read commands together. Never parallelize writes."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {}
        def collect(*args):
            if not pending:
                pending.update({cmd: pool.submit(profile_cli, *cmd, viewer=viewer) for cmd in vpn_profile.READ_STEPS})
            reply = pending[args].result()
            if config is not None and args == ('config', 'show'):
                config.append(reply)
            return reply
        return vpn_profile.read(collect)


def require_guard():
    if not guarded():
        raise RuntimeError('Cannot verify the kill switch. Check firewall status before browsing.')


def stop_for_edit():
    require_guard()
    run('systemctl', 'stop', UNIT, timeout=75)
    if (Path('/sys/class/net/tun0').exists() or
            run('systemctl', 'show', '-p', 'ActiveState', '--value', UNIT) != 'inactive'):
        raise RuntimeError('Tunnel did not stop.')
    require_guard()


def restart_profile(previous):
    require_guard()
    run('systemctl', 'start', UNIT, timeout=115)
    verify_connection()
    current = tunnel_key()
    if not current or session(current) == previous:
        raise RuntimeError('Could not verify a new session.')
    require_guard()


def apply_connected(request):
    # Called only by the administrator helper under both foreground locks.
    old = vpn_profile.validate(request['before'])
    new = vpn_profile.validate(request['after'])
    if new['mode'] == 'selective' and not new['selective']:
        raise ValueError('Add a website before using Selective mode.')
    def apply():
        vpn_profile.save(ROOT, profile_cli, old, new, read_profile)

    def recover(committed):
        if committed:
            vpn_profile.save(ROOT, profile_cli, new, old, read_profile)
        if read_profile() != old or vpn_profile.expected(ROOT) not in (None, old):
            raise RuntimeError('Previous settings could not be verified.')

    if old != read_profile() or vpn_profile.expected(ROOT) not in (None, old):
        raise RuntimeError('Profile changed. Reopen settings.')
    if old == new:
        return old
    reconnect_edit(request, apply, recover)
    return new


def reconnect_edit(request, apply, recover):
    key = tunnel_key()
    if not key or 'table inet adguard_killswitch' in run('nft','list','tables').splitlines():
        raise RuntimeError('Connection changed. Reopen settings.')
    previous = session(key)
    location((ROOT/'city').read_text().strip())
    temporary = not has_guard_table() and not armed()
    if request.get('guard') is not (not temporary):
        raise RuntimeError('Connection changed. Reopen settings.')
    if temporary:
        guard(True, request['lan'], request['tailscale'])
    require_guard()
    if tunnel_key() != key or session(key) != previous:
        raise RuntimeError('Connection changed. Reopen settings.')
    committed = False
    try:
        stop_for_edit()
        apply()
        committed = True
        restart_profile(previous)
    except Exception:
        try:
            stop_for_edit()
            recover(committed)
            restart_profile(previous)
        except Exception:
            set_recovery(False)
            # Do not leave an unverified tunnel available via the tun0 exception.
            run('systemctl','stop',UNIT,timeout=75,check=False)
            require_guard()
            raise RuntimeError('Recovery unconfirmed. Kill switch retained. Check VPN status.') from None
        raise RuntimeError('Apply failed. Previous settings and tunnel restored. Kill switch retained.') from None
    if temporary:
        guard(False)


def quantum_setting():
    return cli_settings.quantum(profile_cli('config', 'show'))


def set_quantum(value):
    if value not in ('on', 'off'):
        raise ValueError('Invalid encryption preference.')
    profile_cli('config', 'set-post-quantum', value)
    if quantum_setting() != value:
        raise RuntimeError('Could not verify post-quantum encryption.')


def change_quantum(request):
    old, new = request['before'], request['after']
    if (old not in ('on','off') or new not in ('on','off') or old == new
            or request['lan'] not in ('off','on') or request['tailscale'] not in ('off','auto')
            or type(request['guard']) is not bool):
        raise ValueError('Invalid encryption request.')
    if quantum_setting() != old:
        raise RuntimeError('Setting changed. Reopen settings. No change was made.')

    def recover(committed):
        # The CLI can fail after writing the preference.
        if quantum_setting() != old:
            set_quantum(old)

    if request['mode'] == 'online':
        verify_profile()
        reconnect_edit(request, lambda: set_quantum(new), recover)
    elif request['mode'] == 'offline' and not request['guard']:
        require_disconnected()
        try:
            set_quantum(new)
        except Exception:
            recover(False)
            raise
    else:
        raise RuntimeError('Connection changed. No change was made.')
    return new


def account_details():
    # Recheck under the foreground lock after any authorization prompt.
    if require_disconnected('Disconnect the VPN to view account details.') != 'offline':
        return {}
    return read_license()


def read_license():
    # Never forward raw CLI output (including errors) to the desktop.
    # The CLI can identify the account even when its license query fails.
    check_cli()
    try:
        reply = sp.run([CLI, 'license'], input='', text=True, env=ENV, timeout=45,
                       stdout=sp.PIPE, stderr=sp.STDOUT)
    except (OSError, ValueError, sp.SubprocessError):
        raise RuntimeError('Could not read account details.') from None
    return cli_settings.license_fields(reply.stdout, reply.returncode)


def view_profile():
    """Authorized display path only. Never use this for verification or mutation."""
    key = tunnel_key()
    identity = session(key) if key else None
    saved = vpn_profile.expected(ROOT) if key else None
    response = {'saved': saved} if saved is not None else read_profile(viewer=True)
    if tunnel_key() != key or (key and session(key) != identity):
        raise RuntimeError('Connection changed. Reopen settings.')
    return response


def edit_profile(action, request):
    # Only the administrator save path may change the machine-wide indicator.
    if action == 'profile-read':
        return view_profile()
    if 'acknowledge' not in request:
        return change_profile(action, request)
    enabled = request['acknowledge']
    before = vpn_profile.validate(request['before'])
    after = vpn_profile.validate(request['after'])
    if type(enabled) is not bool or (enabled and not vpn_profile.bypass_fingerprint(after)):
        raise ValueError('Invalid acknowledgement.')
    if before == after:
        # Already under the editor and foreground locks. No tunnel operations.
        if vpn_profile.expected(ROOT) != after or read_profile() != after:
            raise RuntimeError('Profile changed. Reopen settings.')
    else:
        after = change_profile(action, request)
    try:
        vpn_profile.acknowledge(ROOT, after, enabled)
    except OSError:
        raise RuntimeError('Could not store acknowledgement. Reopen settings to verify changes.') from None
    return after


def change_profile(action, request):
    if action == 'profile-apply':
        return apply_connected(request)
    require_disconnected()
    return vpn_profile.save(ROOT, profile_cli, request['before'], request['after'], read_profile)


def require_disconnected(message='Disconnect before saving settings.'):
    tables = run('nft', 'list', 'tables').splitlines()
    if (has_guard_table(tables) or 'table inet adguard_killswitch' in tables
            or Path('/sys/class/net/tun0').exists()
            or run('systemctl', 'show', '-p', 'ActiveState', '--value', UNIT) not in ('inactive', 'failed')):
        raise RuntimeError(message)
    mode = cli_status()['mode']
    if mode not in ('offline', 'login'):
        raise RuntimeError(message)
    return mode


def routing_status(info):
    saved = vpn_profile.expected(ROOT)
    info.pop('bypass_acknowledged', None)
    if saved:
        if vpn_profile.acknowledged(ROOT, saved):
            info['bypass_acknowledged'] = True
        info['dns_policy'] = 'system' if saved['system'] else 'vpn'
        if saved['mode'] == 'selective' or saved['general']:
            info['site_mode'] = saved['mode']
    return info


def verify_profile(config=None):
    saved = vpn_profile.expected(ROOT)
    if saved and read_profile(config) != saved:
        raise RuntimeError('DNS or sites changed. Review and save settings before connecting.')
    return saved


def configure_profile():
    """Apply only documented options in the manager-owned profile."""
    initial = []
    saved = verify_profile(initial)
    change_dns = 'on' if saved and not saved['system'] else 'off'
    settings = (
        ('Mode', 'tun', 'set-mode', 'TUN'),
        ('Tunnel routing mode', 'auto', 'set-tun-routing-mode', 'AUTO'),
        ('Change system DNS', change_dns, 'set-change-system-dns', change_dns),
        ('Crash reporting', 'off', 'set-crash-reporting', 'off'),
        ('Send anonymized usage data', 'off', 'set-telemetry', 'off'),
        ('Update channel', 'release', 'set-update-channel', 'release'),
    )

    def read_config():
        raw = initial.pop() if initial else run(CLI, 'config', 'show')
        return cli_settings.options(raw, {key for key, *_ in settings})

    current = read_config()
    missing = [key for key, *_ in settings if key not in current]
    if missing:
        raise RuntimeError('Missing CLI settings: ' + ', '.join(missing))
    changed = False
    for key, value, command, arg in settings:
        if current.get(key) != value:
            run(CLI, 'config', command, arg)
            changed = True
    if changed:
        current = read_config()
    for key, value, *_ in settings:
        if current.get(key) != value:
            raise RuntimeError(f'Could not verify {key}. Connection cancelled.')


def wait_for_network():
    for _ in range(30):
        if run('ip', '-4', 'route', 'show', 'default'):
            return
        time.sleep(1)
    raise RuntimeError('Network unavailable after 30 seconds. Automatic connection skipped.')


def connect(city, kill, lan='on', ts='auto'):
    location(city)
    if Path('/sys/class/net/tun0').exists():
        raise RuntimeError('Disconnect the existing tunnel before connecting.')
    tables=run('nft','list','tables').splitlines()
    if 'table inet adguard_killswitch' in tables:
        raise RuntimeError('Existing VPN firewall detected. Stop the legacy VPN first.')
    if has_guard_table(tables) or armed() or (RUNTIME/'route.armed').is_file():
        raise RuntimeError('Existing kill switch detected. Check firewall status before connecting.')
    if kill:
        guard(True,lan,ts)
    configure_profile()
    save_city(city)
    run('systemctl','restart',UNIT,timeout=65)
    return verify_connection()


def save_city(city):
    path=ROOT/'city.tmp'
    path.write_text(city+'\n')
    path.replace(ROOT/'city')


def switch_location(city,kill,lan,ts):
    """Under the foreground lock, restart only a live manager-owned tunnel."""
    location(city)
    check_cli()
    old=tunnel_key()
    if not old:
        raise RuntimeError('No managed VPN connection. No change was made.')
    previous=session(old)
    tables=run('nft','list','tables').splitlines()
    if 'table inet adguard_killswitch' in tables:
        raise RuntimeError('Legacy VPN firewall detected. No change was made.')
    verify_profile()
    temporary=not has_guard_table(tables) and not armed()
    if temporary:
        guard(True,lan,ts)
    if not guarded():
        raise RuntimeError('Cannot verify the kill switch. Switching cancelled.')
    # Restart invokes the unit stop/start without the ordinary disconnect path,
    # which would open the firewall. Never remove protection on failure.
    path=ROOT/'city'
    original=path.read_text().strip() if path.is_file() else None
    resume=not temporary and (RUNTIME/'reconnect').is_file()
    set_recovery(False)
    try:
        save_city(city)
        run('systemctl','restart',UNIT,timeout=135)
        info=verify_connection()
        current=tunnel_key()
        if not current or session(current)==previous:
            raise RuntimeError('Could not confirm a new VPN session.')
        if not guarded():
            raise RuntimeError('Kill switch verification failed after switching.')
    except Exception:
        if original is None:
            path.unlink(missing_ok=True)
        else:
            save_city(original)
            if resume and guarded():
                set_recovery(True)
        raise
    if temporary and not kill:
        guard(False)
    return info


def verify_connection():
    deadline = time.monotonic() + 10
    while True:
        try:
            info = inspect()
            if info['mode'] == 'online':
                if 'ip' not in info:
                    info['ip'] = public_ip()
                return info
            if info['mode'] != 'offline':
                raise RuntimeError('AdGuard requires setup or sign-in.')
            reason = 'AdGuard still reports disconnected.'
        except TunnelPending as exc:
            reason = str(exc)
        if time.monotonic() >= deadline:
            raise RuntimeError(reason)
        time.sleep(.5)


def location_list():
    # Read-only queries never acquire the tunnel control lock or change firewall policy.
    tables=run('nft','list','tables').splitlines()
    if (Path('/sys/class/net/tun0').exists() or
            any(table in tables for table in
                ('table inet avm_guard','table inet adguard_killswitch'))):
        raise RuntimeError('Refresh locations only while disconnected.')
    runtime()
    with (RUNTIME/'list.lock').open('a') as lock:
        if not try_lock(lock):
            raise RuntimeError('A location refresh is already running.')
        try:
            data=run(CLI,'list-locations',data='',timeout=60)
        except RuntimeError:
            raise RuntimeError('Could not load locations. Check CLI installation and sign-in.') from None
        except sp.TimeoutExpired:
            raise RuntimeError('Location request timed out. Refresh when disconnected.') from None
        return locations.parse(data)


def launch():
    secure_profile()
    check_cli()
    # Recheck in the unit after stopping the old session. The watchdog
    # cannot write the CLI profile, and must never block Disconnect on a read.
    if (RUNTIME/'reconnect').is_file():
        require_guard()
        verify_profile()
        require_guard()
    os.execve(CLI,[CLI,'connect','-4',*destination_args((ROOT/'city').read_text().strip()),'-y'],ENV)


def main(action, city='Toronto', switch='on', lan='on', ts='auto'):
    if lan not in ('on','off') or ts not in ('auto','off'):
        raise ValueError('Invalid kill-switch exceptions')
    if os.geteuid() or switch not in ('on','off'):
        raise ValueError('Administrator authorization and a valid switch are required.')
    secure_profile()
    os.chdir(ROOT)
    if action == 'profile-read':
        # A slow viewer must never reserve the command lock. Serialize it
        # against profile saves only. Save always rechecks the live snapshot.
        with open('editor.lock', 'a') as editor:
            if not try_lock(editor):
                raise RuntimeError('Another VPN command is running. No change was made.')
            print(json.dumps(edit_profile(action, None)))
        return
    if action in ('profile-save', 'profile-apply', 'quantum'):
        raw = sys.stdin.buffer.read(vpn_profile.LIMIT + 1)
        if len(raw) > vpn_profile.LIMIT:
            raise ValueError('Profile too large.')
        request = json.loads(raw)
        with open('editor.lock','a') as editor, open('lock','a') as lock, open('command.lock','a') as command:
            if not try_lock(editor):
                raise RuntimeError('Another VPN command is running. No change was made.')
            with foreground(lock, command):
                if action == 'quantum':
                    print(json.dumps(change_quantum(request)))
                else:
                    print(json.dumps(edit_profile(action, request)))
        return
    if action=='locations':
        print(json.dumps(location_list()))
        return
    if action=='status':
        prime_status_city()
    with open('lock','a') as lock, open('command.lock','a') as command:
        if action=='watch':
            return watch(lock)
        with foreground(lock, command):
            if action == 'account':
                print(json.dumps(account_details()))
                return
            if action not in ('status','network','guard'):
                os.utime(command.fileno())
            return perform(action, city, switch, lan, ts)



def try_lock(file):
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


@contextmanager
def foreground(lock, command, timeout=30):
    # Reserve the next turn. A second click must never run later by surprise.
    if not try_lock(command):
        raise RuntimeError('Another VPN command is running. No change was made.')
    try:
        deadline = time.monotonic() + timeout
        while not try_lock(lock):
            if time.monotonic() >= deadline:
                raise RuntimeError('Status check did not finish. No change was made.')
            time.sleep(.05)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    finally:
        fcntl.flock(command, fcntl.LOCK_UN)


def poll_snapshot(lock, cache=None):
    if not try_lock(lock):
        return None
    try:
        return snapshot(cache)
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)


def refresh_city(info, cache, pool):
    key=cache['key']
    saved=cached_city(key)
    if saved:
        info['city']=saved
        if cached_city(key,240):
            cache.pop('lookup',None)
            cache.pop('retry',None)
            return
    now=time.monotonic()
    lookup=cache.get('lookup')
    if lookup is not None and lookup.done():
        del cache['lookup']
        try:
            city=lookup.result()
        except (OSError,RuntimeError,sp.SubprocessError,ValueError):
            cache['retry']=now+60
        else:
            if city:
                if tunnel_key()!=key:
                    raise TunnelPending('Tunnel changed during location lookup.')
                info['city']=city
                return
            cache['retry']=now+3
    if 'lookup' not in cache and now>=cache.get('retry',0):
        cache['lookup']=pool.submit(lookup_city,key)
    if not saved:
        info['metadata']='pending' if 'lookup' in cache else 'unconfirmed'


def refresh_path(info,cache,pool):
    # Never reuse an address as proof after tunnel replacement or a failed probe.
    now=time.clock_gettime(time.CLOCK_BOOTTIME)
    probe=cache.get('probe')
    if probe is not None and probe.done():
        del cache['probe']
        cache.pop('ip',None)
        ip=probe.result()
        if tunnel_key()!=cache['key']:
            raise TunnelPending('Tunnel changed during IP check.')
        cache.update(ip=ip,verified=cache['requested'])
    age=now-cache.get('verified',0)
    if 'probe' not in cache and ('ip' not in cache or age>=30):
        cache['requested']=now
        cache['probe']=pool.submit(public_ip)
    if 'ip' in cache and age<45:
        info.update(mode='online',ip=cache['ip'])
        attach_stats(info,cache['key'])
        refresh_city(info,cache,pool)
        add_request(info,cache['key'])


def watch(lock):
    # Leave the existing two slots available for tunnel probes and city lookup.
    with ThreadPoolExecutor(max_workers=3) as pool:
        monitor(lock,pool)


def monitor(lock,pool):
    cache={}
    catalog=None
    quantum=None
    requested=False
    pending_since=None
    fd=sys.stdin.fileno()
    requests=[fd] if stat.S_ISFIFO(os.fstat(fd).st_mode) else []
    while True:
        started=time.monotonic_ns()
        try:
            info=poll_snapshot(lock,cache)
            if info is None:
                time.sleep(1)
                continue
            if info['mode']=='checking':
                refresh_path(info,cache,pool)
            elif info['mode']!='offline':
                cache.clear()
        except Exception as exc:
            cache.clear()
            info=dict(mode='error',error=str(exc),guard=None)
            try:
                info['guard']=guard_status(info)
            except (OSError, RuntimeError, ValueError, sp.TimeoutExpired, KeyError):
                pass
        try:
            if requested:
                requested=False
                if info['mode']=='offline' and info.get('guard') is False:
                    catalog=pool.submit(location_list)
                else:
                    print(json.dumps(dict(catalog=[])),flush=True)
            if catalog is not None and catalog.done():
                try:
                    rows=catalog.result()
                except Exception:
                    rows=[]
                print(json.dumps(dict(catalog=rows)),flush=True)
                catalog=None
            if quantum is not None and quantum.done():
                try:
                    value=quantum.result()
                except (OSError,RuntimeError,ValueError,sp.SubprocessError):
                    value=None
                quantum=None
                print(json.dumps(dict(quantum=value)),flush=True)
            print(json.dumps(dict(info,started=started)),flush=True)
        except BrokenPipeError:
            with open(os.devnull,'w') as sink:
                os.dup2(sink.fileno(),sys.stdout.fileno())
            return
        # The monitor accepts only fixed, read-only requests.
        # The query rechecks the live firewall and interface after a disconnect.
        # Keep fast replies responsive without repeating all firewall and
        # process queries twice per second throughout a slow CLI lookup.
        if 'probe' in cache or catalog is not None or quantum is not None:
            now=time.monotonic()
            if pending_since is None:
                pending_since=now
            delay=0.5 if now-pending_since<2 else 2
        else:
            pending_since=None
            delay=8
        if select.select(requests,[],[],delay)[0]:
            command=os.read(fd,1)
            if command==b'L':
                requested=catalog is None
            elif command==b'Q':
                if quantum is None:
                    quantum=pool.submit(quantum_setting)
            else:
                return


def perform(action, city, switch, lan='on', ts='auto'):
    if action=='secure-cli':
        secure_cli()
        return
    if action=='status':
        print(json.dumps(snapshot()),flush=True)
        return
    info=None
    if action=='off':
        set_recovery(False)
        run('systemctl','stop',UNIT,timeout=70)
        guard(False)
    elif action=='switch':
        info=switch_location(city,switch=='on',lan,ts)
    elif action in ('on','autoconnect'):
        if action=='autoconnect':
            wait_for_network()
        info=connect(city,switch=='on',lan,ts)
    elif action=='network':
        if switch!='on' or not guarded() or not tunnel_key():
            raise RuntimeError('A protected manager tunnel is required to change live exceptions.')
        guard(True,lan,ts)
        print(json.dumps(dict(lan=lan,tailscale=ts)))
        return
    elif action=='guard':
        info=inspect()
        if info['mode']!='online':
            raise RuntimeError('Connect first')
        guard(switch=='on',lan,ts)
    elif action in ('install','update','login','logout'):
        if guarded() or Path('/sys/class/net/tun0').exists() or has_guard_table():
            raise RuntimeError('Disconnect first. This operation uses your regular Internet connection.')
        if action=='install':
            if Path(CLI).exists() or Path(CLI).is_symlink():
                raise RuntimeError('CLI already installed')
            install_cli()
        elif action=='login':
            check_cli()
            with sp.Popen([CLI,'login'],env=ENV,stdout=sp.PIPE,stdin=sp.PIPE,
                          stderr=sp.STDOUT,text=True) as proc:
                for line in proc.stdout:
                    url=re.search(r'https://auth\.adguard\.io/device_code\?user_code=[A-Za-z0-9-]+',line)
                    if url:
                        print(url[0],flush=True)
                if proc.wait():
                    raise RuntimeError('Sign-in failed or expired')
        else:
            run(CLI,action,data='y\n',timeout=180,umask=0o022 if action=='update' else -1)
            if action=='update':
                check_cli()
    else:
        raise ValueError('Unknown operation')
    if action=='off':
        print(json.dumps(dict(mode='offline',guard=False)))
        return
    if info is None:
        info=inspect()
    info['guard']=guard_status(info)
    if action in ('on','autoconnect','guard','switch'):
        set_recovery(info['mode']=='online' and info['guard'] and armed())
    print(json.dumps(routing_status(info)),flush=True)


if __name__=='__main__':
    try:
        if sys.argv[1:]==['remove-secondary']:
            with guard_lock():
                route_guard.remove(run,RUNTIME/'route.armed')
            sys.exit(0)
        if sys.argv[1:]==['guard-watch']:
            guard_watch()
            sys.exit(0)
        if sys.argv[1:] in (['adopt-guard'],['adopt-session']):
            adopt_guard(upgrade=sys.argv[1]=='adopt-session')
            sys.exit(0)
        if sys.argv[1:]==['secure-profile']:
            secure_profile()
            # Remove only the obsolete 1.4.2 subscription cache on upgrade.
            (ROOT/'subscription.json').unlink(missing_ok=True)
            sys.exit(0)
        if sys.argv[1:]==['stop']:
            check_cli()
            os.execve(CLI,[CLI,'disconnect'],ENV)
        if sys.argv[1:]==['launch']:
            launch()
        main(*sys.argv[1:])
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
