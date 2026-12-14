#!/bin/bash
# Disposable Ubuntu CI VM only. Scope all DNS routes to a synthetic test suffix.
set -euo pipefail
test "$(id -u)" = 0
ns=avm-resolver-$$
ip netns add "$ns"
links=()
cleanup() {
    if [[ -n "${server:-}" ]]; then kill "$server" || true; fi
    for dev in "${links[@]}"; do ip link del "$dev" || true; done
    ip netns del "$ns"
}
trap cleanup EXIT
for i in 1 2 3; do
    dev=avmdns$i
    ip link add "$dev" type veth peer name "peer$i" netns "$ns"
    links+=("$dev")
    ip addr add "192.0.2.$((i*4+1))/30" dev "$dev"
    ip -n "$ns" addr add "192.0.2.$((i*4+2))/30" dev "peer$i"
    ip -n "$ns" link set "peer$i" up
    ip link set "$dev" up
done
ip netns exec "$ns" python3 -u - <<'DNS' &
import socket,selectors
sel=selectors.DefaultSelector()
for i in (1,2,3):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    s.bind(('192.0.2.'+str(i*4+2),53))
    sel.register(s,selectors.EVENT_READ,i)
while True:
    for k,_ in sel.select():
        packet,origin=k.fileobj.recvfrom(4096)
        end=packet.index(b'\x00',12)+5
        question=packet[12:end]
        assert question.endswith(bytes.fromhex('00010001'))
        answer=packet[:2]+bytes.fromhex('81800001000100000000')+question
        answer+=bytes.fromhex('c00c00010001000000010004')+bytes([198,51,100,k.data])
        k.fileobj.sendto(answer,origin)
DNS
server=$!
sleep 2
kill -0 "$server"
suffix=avm-lab.example.org
set_link() {
    resolvectl default-route "avmdns$1" no
    resolvectl dns "avmdns$1" "192.0.2.$(($1*4+2))"
    resolvectl domain "avmdns$1" "~$2"
}
check_link() {
    local reply
    reply=$(timeout 12 resolvectl --cache=no --type=A query "$1.$suffix.")
    echo "SPLIT $1 $reply"
    grep -Fq "198.51.100.$2" <<< "$reply"
}
# Nested test suffixes model the relative priorities without hijacking real DNS.
set_link 1 "$suffix"
set_link 2 "tail.vpn.$suffix"
check_link public.vpn 1
check_link nas.tail.vpn 2
set_link 3 "vpn.$suffix"
check_link public.vpn 3
check_link nas.tail.vpn 2
check_link lan 1
resolvectl revert avmdns3
check_link public.vpn 1
check_link nas.tail.vpn 2
set_link 3 "vpn.$suffix"
check_link public.vpn 3
ip link del avmdns3
links=(avmdns1 avmdns2)
sleep 1
check_link public.vpn 1
check_link nas.tail.vpn 2
echo 'SPLIT passed DNS selection, split suffix, explicit restore and interface removal'
