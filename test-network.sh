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

# A previously installed firewall must bypass even an unresponsive CLI.
nft add table inet adguard_killswitch
timeout 5 /usr/lib/avm/backend status | python3 -c 'import sys,json; assert json.load(sys.stdin)["mode"]=="external"'
nft list table inet adguard_killswitch
echo 'Legacy firewall recognized and retained'
