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
python3 -c "import backend; print(backend.rules(''))" | nft -f -
python3 -c 'import backend; assert backend.guarded()'
probe 192.168.50.2
ip link set wired down
ip link set wired name tun0
ip link set tun0 up
probe 192.0.2.2
ip link set tun0 down
ip link set tun0 name wired
ip link set wired up
ip -6 addr replace 2001:db8::1/64 dev wired nodad
probe 192.168.50.2
for address in 192.0.2.2 2001:db8::2; do
    if probe "$address"; then echo "Unexpected direct route to $address"; exit 1; fi
done
python3 -c 'import backend; assert backend.guarded()'
nft delete table inet avm_guard
nft add table inet avm_guard
python3 -c 'import backend; assert not backend.guarded(); backend.guard(False); assert not backend.has_guard_table()'
probe 192.0.2.2
probe 2001:db8::2
echo 'Direct IPv4/IPv6 blocked after simulated tunnel loss, LAN reachable, recovery verified'

# Exercise LAN and simulated overlay exceptions with actual nftables packets.
blocked() { if probe "$1"; then echo "Unexpected access to $1"; exit 1; fi; }
python3 -c 'import backend as b; b.guard(True,"off","off"); opts={}; assert b.guarded(network=opts); assert opts==dict(lan="off",tailscale="off"),opts'
blocked 192.168.50.2
blocked 192.0.2.2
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
refresh_tail initial
blocked 192.0.2.2
refresh_tail active
probe 192.0.2.2
rmdir "/sys/fs/cgroup/$group"
mkdir "/sys/fs/cgroup/$group"
refresh_tail active
probe 192.0.2.2
refresh_tail inactive
blocked 192.0.2.2
rmdir "/sys/fs/cgroup/$group" "/sys/fs/cgroup/${group%/*}"
nft delete table inet avm_guard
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
