#!/bin/bash
# CI only. Run inside an isolated network namespace on a disposable runner.
set -euo pipefail
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)"
peer=avm-test-$$
ip netns add "$peer"
trap 'ip netns del "$peer"' EXIT
ip link set lo up
ip link add wired type veth peer name remote netns "$peer"
ip link set wired up
ip -n "$peer" link set remote up
for subnet in 192.0.2 192.168.50; do
    ip addr add "$subnet.1/24" dev wired
    ip -n "$peer" addr add "$subnet.2/24" dev remote
done
ip -6 addr add 2001:db8::1/64 dev wired nodad
ip -n "$peer" -6 addr add 2001:db8::2/64 dev remote nodad
probe() { ping -q -c 1 -W 1 "$1" >/dev/null; }
probe 192.0.2.2
probe 2001:db8::2
# All targets belong to the isolated peer. No real tunnel or external routes.
ip netns exec "$peer" python3 -u - <<'SERVER' &
import socket,selectors
sel=selectors.DefaultSelector()
for family,addr in ((socket.AF_INET,'192.0.2.2'),(socket.AF_INET,'192.168.50.2'),(socket.AF_INET6,'2001:db8::2')):
    for port,kind in ((53,1),(53,2),(443,1),(443,2)):
        s=socket.socket(family,kind)
        if family==socket.AF_INET6:
            s.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
        s.bind((addr,port))
        if kind==1:
            s.listen()
        sel.register(s,selectors.EVENT_READ,kind)
while True:
    for k,_ in sel.select():
        if k.data==1:
            c,_=k.fileobj.accept()
            with c:
                c.sendall(c.recv(512))
        else:
            msg,remote=k.fileobj.recvfrom(512)
            k.fileobj.sendto(msg,remote)
SERVER
server=$!
trap 'kill "$server" 2>/dev/null || true; ip netns del "$peer"' EXIT
sleep .3
kill -0 "$server"
traffic() {
runner=()
if [[ "$1" = service ]]; then
    runner=(systemd-run --quiet --pipe --wait --collect --slice=avm.slice -p "NetworkNamespacePath=/proc/$$/ns/net")
fi
"${runner[@]}" /usr/bin/python3 - "$@" "$(readlink /proc/self/ns/net)" <<'CLIENT'
import sys,socket,os,subprocess,json
name,public,local,net=sys.argv[1:]
assert os.readlink('/proc/self/ns/net')==net
def nft(*args):
    return subprocess.check_output(['nft',*args])
nft('add','table','inet','avm_test_counts')
nft('add','chain','inet','avm_test_counts','out','{ type filter hook output priority 10; policy accept; }')
def sent():
    entries=json.loads(nft('-j','list','chain','inet','avm_test_counts','out'))['nftables']
    return sum(x['counter']['packets'] for e in entries if 'rule' in e for x in e['rule']['expr'] if 'counter' in x)

for addr,want in [('192.0.2.2',public),('2001:db8::2',public),('192.168.50.2',local)]:
    for port in (53,443):
        for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
            with socket.socket(socket.AF_INET6 if ':' in addr else socket.AF_INET,kind) as s:
                nft('flush','chain','inet','avm_test_counts','out')
                proto='tcp' if kind==socket.SOCK_STREAM else 'udp'
                nft('add','rule','inet','avm_test_counts','out','ip6' if ':' in addr else 'ip','daddr',addr,proto,'dport',str(port),'counter')
                s.settimeout(0.4 if want=='deny' else 2)
                try:
                    s.connect((addr,port))
                    s.sendall(b'avm-probe')
                    received=s.recv(512)
                except (PermissionError, TimeoutError):
                    assert sent()==0,(name,addr,port,kind,"packet passed guard")
                    assert want=='deny',(name,addr,port,kind,'unexpected firewall denial')
                else:
                    assert want=='allow' and received==b'avm-probe',(name,addr,port,kind,received)
                    assert sent()>0,(name,addr,port,kind,'observer missing')
nft('delete','table','inet','avm_test_counts')
print('ROUTING',name,'global-v4-v6',public,'private-v4',local,'TCP+UDP 53+443')
CLIENT
}
iptables-legacy -N AVM_TEST_FOREIGN
ip6tables-legacy -N AVM_TEST_FOREIGN
traffic baseline allow allow
python3 -c "import backend as b; b.save_guard_options('on','auto'); print(b.rules(''))" | nft -f -
python3 -c 'import backend as b; assert not b.guarded() and b.guarded(primary_only=True); b.adopt_guard(); assert b.armed() and b.guarded()'
nft add rule inet avm_guard output ip daddr 192.0.2.2 accept
python3 -c 'import backend as b; assert not b.guarded(refresh=True)'
python3 -c 'import backend as b; b.guard(True)'
nft flush chain inet avm_guard output
python3 -c 'import backend as b; assert not b.guarded()'
python3 -c 'import backend as b; b.guard(True)'
echo 'Extra accept and missing rules rejected'
# Model loss of owned secondary chains in this isolated namespace.
python3 - <<'PY'
import backend as b
marker=b.RUNTIME/'route.armed'
b.route_guard.remove(b.run,marker)
marker.touch(mode=0o600)
assert not b.guarded() and b.guarded(primary_only=True)
PY
traffic secondary-absent deny allow
# Exercise the installed watchdog in this private namespace only.
mkdir -p /run/systemd/system/avm-guard.service.d
printf '[Service]\nNetworkNamespacePath=/proc/%s/ns/net\n' "$$" >/run/systemd/system/avm-guard.service.d/test.conf
systemctl daemon-reload
systemctl start avm-guard.service
watcher=$(systemctl show -p MainPID --value avm-guard.service)
test "$(readlink /proc/$watcher/ns/net)" = "$(readlink /proc/self/ns/net)"
for attempt in {1..50}; do
    python3 -c 'import backend as b,sys; sys.exit(not b.guarded())' && break
    sleep .2
done
python3 -c 'import backend as b; assert b.guarded()'
echo 'Watchdog restored missing secondary protection'
# Prove enforcement with the primary deliberately absent and recovery paused.
sleep 1
kill -STOP "$watcher"
nft delete table inet avm_guard
traffic primary-absent deny allow
if nft list table inet avm_guard >/dev/null 2>&1; then exit 1; fi
kill -CONT "$watcher"
for attempt in {1..50}; do
    nft list table inet avm_guard >/dev/null 2>&1 && break
    sleep .2
done
if ! python3 -c 'import backend as b; assert b.guarded()'; then
    journalctl -u avm-guard.service -n 25 --no-pager
    exit 1
fi
journalctl -u avm-guard.service --no-pager | grep -F 'Firewall table deletion notification received.'
traffic restored-after-removal deny allow
python3 -c 'import backend as b; b.guard(False)'
sleep 2
python3 -c 'import backend as b; assert not b.has_guard_table() and not b.armed()'
traffic deliberate-disconnect allow allow
for tool in iptables-legacy ip6tables-legacy; do
    "$tool" -S | grep -Fx -- '-N AVM_TEST_FOREIGN'
    "$tool" -X AVM_TEST_FOREIGN
    if "$tool" -S | grep -F AVM_ROUTE_V1; then exit 1; fi
done
systemctl stop avm-guard.service
rm /run/systemd/system/avm-guard.service.d/test.conf
systemctl daemon-reload
python3 -c 'import backend as b; b.guard(True)'
traffic guarded-wired deny allow
probe 192.168.50.2
ip link set wired down
ip link set wired name tun0
ip link set tun0 up
ip -6 addr replace 2001:db8::1/64 dev tun0 nodad
traffic simulated-tunnel allow allow
nft delete table inet avm_guard
traffic secondary-tunnel allow allow
python3 -c 'import backend as b; b.recover_guard(); assert b.guarded()'
probe 192.0.2.2
ip link set tun0 down
ip link set tun0 name wired
ip link set wired up
ip -6 addr replace 2001:db8::1/64 dev wired nodad
traffic tunnel-loss deny allow
# Test the installed retry path in the watchdog sandbox. The disposable unit
# has no VPN binary, credentials or external network access.
fixture="avm-recovery-$$.service"
cat > "/run/systemd/system/$fixture" <<EOF
[Unit]
Description=AVM retry fixture
[Service]
Type=oneshot
RemainAfterExit=yes
NetworkNamespacePath=/proc/$$/ns/net
ExecStart=/usr/bin/true
EOF
systemctl daemon-reload
systemctl start "$fixture"
ip route add default dev wired
systemd-run --wait --pipe --collect --quiet -p "NetworkNamespacePath=/proc/$$/ns/net" \
    -p ProtectSystem=strict -p ProtectHome=yes -p NoNewPrivileges=yes -p ReadWritePaths=/run/avm \
    /usr/bin/python3 -I - "$fixture" "$(readlink /proc/self/ns/net)" <<'PY'
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec,spec_from_loader
from pathlib import Path
import os,sys,tempfile,time
assert os.readlink('/proc/self/ns/net')==sys.argv[2]
sys.path.insert(0,'/usr/lib/avm')
import cli_trust
cli_trust.CLI='/usr/bin/true'
loader=SourceFileLoader('backend','/usr/lib/avm/backend')
b=module_from_spec(spec_from_loader('backend',loader))
loader.exec_module(b)
b.UNIT=sys.argv[1]
assert b.UNIT.startswith('avm-recovery-')
b.ENV['XTABLES_LOCKFILE']=str(b.RUNTIME/'verify.lock')
def identity():
    return b.run('systemctl','show','-p','InvocationID','--value',b.UNIT)
with tempfile.TemporaryDirectory(dir=b.RUNTIME) as root:
    b.ROOT=Path(root)
    (b.ROOT/'city').write_text('Toronto')
    for name in ('lock','command.lock'):
        (b.ROOT/name).touch()
    assert b.armed() and b.guarded() and b.uplinks()
    before=identity()
    assert before and b.recovery_health(False) is False
    b.set_recovery(True)
    stamp=(b.RUNTIME/'reconnect').stat().st_mtime_ns
    plan=b.recovery.Retry()
    b.retry_tunnel(plan,stamp)
    assert identity()==before
    time.sleep(10.1)
    b.retry_tunnel(plan,stamp)
    for _ in range(50):
        if identity() not in ('',before) and b.run('systemctl','is-active',b.UNIT,check=False)=='active':
            break
        time.sleep(.1)
    else:
        raise AssertionError('No restart after simulated tunnel loss')
    assert plan.attempts==1 and b.armed() and b.guarded()
    b.set_recovery(False)
print('Protected recovery restarted the isolated test unit and retained both filters')
PY
ip route del default dev wired
systemctl stop "$fixture"
rm "/run/systemd/system/$fixture"
systemctl daemon-reload
traffic after-retry deny allow
probe 192.168.50.2
for address in 192.0.2.2 2001:db8::2; do
    if probe "$address"; then echo "Unexpected direct route to $address"; exit 1; fi
done
python3 -c 'import backend; assert backend.guarded()'
# Simulate a failed unit restart while the physical route is reachable.
python3 - <<'PY'
from pathlib import Path
from unittest.mock import patch
import subprocess
import tempfile
import backend as b

real_run=b.run
def failed_restart(*args,**kwargs):
    if args==('systemctl','restart',b.UNIT):
        assert b.guarded()
        assert subprocess.run(['ping','-c','1','-W','1','192.0.2.2'],stdout=subprocess.DEVNULL).returncode==1
        raise RuntimeError('simulated restart failure')
    return real_run(*args,**kwargs)

with tempfile.TemporaryDirectory() as folder, patch.object(b,'ROOT',Path(folder)), patch.object(b,'check_cli'), patch.object(b,'tunnel_key',return_value=('1','2')), patch.object(b,'session',return_value=['1','2','3']), patch.object(b,'run',side_effect=failed_restart):
    try:
        b.switch_location('Montreal',True,'on','auto')
    except RuntimeError as error:
        assert str(error)=='simulated restart failure'
    else:
        raise AssertionError('Expected failed restart')
assert b.guarded()
print('Live firewall retained during simulated location switch failure')
# Real nftables on the wired link. Model a profile save with both tunnel
# starts failing. Neither stop nor the recovery path may open direct traffic.
from test_vpn_profile import BASE, EDIT
def fail_start(*args,**kwargs):
    if args[:1]==('systemctl',) and args[-1]==b.UNIT:
        assert b.guarded()
        if args[1]=='show':
            return 'inactive'
        for target in ('192.0.2.2','2001:db8::2'):
            assert subprocess.run(['ping','-c','1','-W','1',target],stdout=subprocess.DEVNULL).returncode==1
        if args[1]=='start':
            raise RuntimeError('simulated start failure')
        assert args[1]=='stop'
        return ''
    return real_run(*args,**kwargs)
with tempfile.TemporaryDirectory() as folder, patch.object(b,'ROOT',Path(folder)), patch.object(b,'tunnel_key',return_value=('1','2')), patch.object(b,'session',return_value=['1','2','3']), patch.object(b,'run',side_effect=fail_start), patch.object(b,'read_profile',return_value=BASE), patch.object(b.vpn_profile,'save') as saved:
    (b.ROOT/'city').write_text('Toronto')
    try:
        b.apply_connected(dict(before=BASE,after=EDIT,guard=True))
    except RuntimeError as error:
        assert 'Recovery unconfirmed' in str(error),error
    else:
        raise AssertionError('Expected failed recovery')
    assert saved.call_count==2
    assert b.guarded()
print('Guard blocked direct IPv4 and IPv6 through simulated profile reconnect and recovery failure')
PY
if probe 192.0.2.2; then echo "Unexpected direct connection after failed switch"; exit 1; fi
nft delete table inet avm_guard
nft add table inet avm_guard
python3 -c 'import backend; assert not backend.guarded(); backend.guard(False); assert not backend.has_guard_table()'
probe 192.0.2.2
probe 2001:db8::2
echo 'Direct IPv4/IPv6 blocked after simulated tunnel loss, LAN reachable, recovery verified'

# Exercise LAN and simulated overlay exceptions with actual nftables packets.
blocked() { if probe "$1"; then echo "Unexpected access to $1"; exit 1; fi; }
python3 -c 'import backend as b; b.guard(True,"off","off"); opts={}; assert b.guarded(network=opts); assert opts==dict(lan="off",tailscale="off"),opts'
traffic lan-off deny deny
nft delete table inet avm_guard
traffic secondary-lan-off deny deny
traffic service allow allow
python3 -c 'import backend as b; b.recover_guard(); assert b.guarded()'
blocked 192.168.50.2
blocked 192.0.2.2
# Force actual NS/NA exchange with LAN disabled. Echo remains blocked.
ip -6 neigh flush dev wired
ip -n "$peer" -6 neigh flush dev remote
if ip netns exec "$peer" ping -6 -q -c 1 -W 1 2001:db8::1 >/dev/null; then echo 'Unexpected direct IPv6 echo reply'; exit 1; fi
ip -n "$peer" -6 neigh show 2001:db8::1 dev remote | grep -q lladdr
ip -6 neigh flush dev wired
# Inspect packets accepted by the output hook without changing AVM's table.
nft add table inet observe
nft 'add chain inet observe after_guard { type filter hook output priority 10; policy accept; }'
nft 'add rule inet observe after_guard udp dport { 67, 547 } counter'
python3 - <<'PY'
import socket as s
from contextlib import closing
with closing(s.socket(s.AF_INET,s.SOCK_DGRAM)) as v4:
    v4.setsockopt(s.SOL_SOCKET,s.SO_BROADCAST,1)
    v4.setsockopt(s.SOL_SOCKET,s.SO_BINDTODEVICE,b"wired\0")
    v4.bind(('',68))
    request=b'\x01'+bytes(235)+bytes.fromhex('63825363350103ff')
    v4.sendto(request,('255.255.255.255',67))
    v4.sendto(request,('192.0.2.2',67))
    try:
        v4.sendto(bytes(260),('192.0.2.2',67))
    except PermissionError:
        pass
    else:
        raise AssertionError('Non-DHCP UDP escaped')
with closing(s.socket(s.AF_INET6,s.SOCK_DGRAM)) as v6:
    v6.bind(('::',546))
    v6.sendto(b'\x01abc',('ff02::1:2',547,0,s.if_nametoindex('wired')))
    try:
        v6.sendto(b'\x01abc',('2001:db8::2',547))
    except PermissionError:
        pass
    else:
        raise AssertionError('Unrestricted DHCPv6 destination')
PY
nft list chain inet observe after_guard | grep -q 'counter packets 3 '
nft delete table inet observe
echo 'DHCP client traffic and IPv6 neighbor discovery verified with LAN off'
ip link set wired down
ip link set wired name tailscale0
ip link set tailscale0 up
python3 -c 'import backend as b; b.guard(True,"on","off")'
blocked 192.168.50.2
group="avmtest$$.slice/tailscaled.service"
mkdir -p "/sys/fs/cgroup/$group"
export group
refresh_tail() {
    python3 - "$1" <<'PY'
import os,sys
from pathlib import Path
import backend as b
group=os.environ['group']
inode=(Path('/sys/fs/cgroup')/group).stat().st_ino
b.tailscale_service=lambda: (group,inode) if sys.argv[1]=='active' else ('',0)
if sys.argv[1]=='initial':
    b.guard(True,'off','auto')
opts={}
assert b.guarded(network=opts,refresh=True)
assert opts==dict(lan='off',tailscale='auto'),opts
PY
}
ip -6 addr replace 2001:db8::1/64 dev tailscale0 nodad
refresh_tail initial
traffic overlay-inactive deny deny
blocked 192.0.2.2
refresh_tail active
traffic overlay-active allow allow
probe 192.0.2.2
rmdir "/sys/fs/cgroup/$group"
mkdir "/sys/fs/cgroup/$group"
refresh_tail active
traffic overlay-active allow allow
probe 192.0.2.2
refresh_tail inactive
traffic overlay-stopped deny deny
blocked 192.0.2.2
rmdir "/sys/fs/cgroup/$group" "/sys/fs/cgroup/${group%/*}"
python3 -c 'import backend as b; b.guard(False)'
echo 'LAN off, Tailscale off, simulated service startup, restart and shutdown verified'

# A previously installed firewall must bypass even an unresponsive CLI.
nft add table inet adguard_killswitch
timeout 5 /usr/lib/avm/backend status | python3 -c 'import sys,json; assert json.load(sys.stdin)["mode"]=="external"'
nft list table inet adguard_killswitch
echo 'Legacy firewall recognized and retained'

# CI runner only. Exercise real ownership and atomic replacement on fixture bytes.
python3 - <<'PY'
import hashlib,os,tempfile
from pathlib import Path
import cli_trust as t
with tempfile.TemporaryDirectory(dir='/root') as folder:
    t.VENDOR=Path(folder)/'adguardvpn_cli'
    t.CLI=folder+'/entry'
    t.VENDOR.mkdir()
    exe=t.VENDOR/t.NAME
    exe.write_bytes(b'fixture')
    exe.chmod(0o755)
    t.REVIEWED=hashlib.sha256(b'fixture').hexdigest()
    Path(t.CLI).symlink_to(exe)
    os.chown(exe,1000,1000)
    os.chown(t.VENDOR,1000,0)
    assert t.preflight()=='review'
    t.secure_cli()
    assert t.preflight()=='ready'
    assert exe.stat().st_uid==t.VENDOR.stat().st_uid==0
    assert exe.read_bytes()==b'fixture'
print('Verified user-owned to administrator-owned CLI migration')
PY
