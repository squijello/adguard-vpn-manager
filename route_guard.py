"""Second outbound route check. Use the legacy kernel API, never iptables-nft."""
from functools import lru_cache
import re
import shlex

CHAIN = 'AVM_ROUTE_V1'
JUMP = f'-m comment --comment avm-route-v1 -j {CHAIN}'
TOOLS = ('iptables-legacy', 'ip6tables-legacy')
LOCAL = (('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','224.0.0.0/4'),
         ('fc00::/7','fe80::/10','ff00::/8'))


def policy(ip6, lan, group, inode, clients):
    if lan not in ('on','off') or (group and not re.fullmatch(r'(?:[\w.@-]+\.slice/)+tailscaled\.service',group)):
        raise ValueError('Invalid route exceptions')
    # RETURN keeps the rest of the host's OUTPUT policy in force.
    lines=['-o lo -j RETURN','-o tun0 -j RETURN','-m cgroup --path avm.slice -j RETURN']
    if group:
        lines.extend([f'-m cgroup --path {group} -m comment --comment avm-ts-{int(inode)} -j RETURN',
                      '-o tailscale0 -j RETURN'])
    else:
        lines.append('-o tailscale0 -j DROP')
    if lan=='on':
        lines.extend(f'-d {addr} -j RETURN' for addr in LOCAL[ip6])
    for uid in clients:
        owner=f'-m owner --uid-owner {int(uid)}'
        if ip6:
            for addr in ('ff02::1:2','fe80::/10'):
                lines.append(f'-p udp --sport 546 --dport 547 -d {addr} {owner} -j RETURN')
        else:
            # Skip the variable IPv4 header. Check BOOTREQUEST and the DHCP cookie.
            request='0>>22&0x3C@8>>24=1&&0>>22&0x3C@244=0x63825363'
            lines.append(f'-p udp --sport 68 --dport 67 {owner} -m u32 --u32 "{request}" -j RETURN')
    if ip6:
        for kind,addr in ((133,'ff02::2'),(135,'ff02::1:ff00:0/104'),(136,'ff02::1')):
            base=f'-p ipv6-icmp --icmpv6-type {kind}/0 -m hl --hl-eq 255'
            lines.append(f'{base} -d {addr} -j RETURN')
            if kind!=133:
                for size in (64,72):
                    lines.append(f'{base} ! -d ff00::/8 -m length --length {size} -j RETURN')
    lines.append('-j DROP')
    return tuple(f'-A {CHAIN} {rule}' for rule in lines)


def transaction(lines, present):
    commands=['*filter']
    if present:
        commands.extend([f'-D OUTPUT {JUMP}', f'-F {CHAIN}'])
    if lines:
        if not present:
            commands.append(f'-N {CHAIN}')
        commands.extend(lines)
        commands.append(f'-I OUTPUT 1 {JUMP}')
    elif present:
        commands.append(f'-X {CHAIN}')
    return '\n'.join(commands+['COMMIT',''])


def state(text):
    output=[line for line in text.splitlines() if line.startswith('-A OUTPUT ')]
    jump=shlex.split('-A OUTPUT '+JUMP)
    links=[i for i,line in enumerate(output) if CHAIN in line and shlex.split(line)==jump]
    if f'-N {CHAIN}' not in text.splitlines() and not links:
        return None
    if len(links)!=1:
        raise RuntimeError('Unrecognized route guard chain. No changes made.')
    return links[0],tuple(line for line in text.splitlines() if line.startswith(f'-A {CHAIN} '))


@lru_cache(maxsize=16)
def reference(run, tool, lines):
    # Render in a disposable network namespace, with no host route changes.
    if tool not in TOOLS:
        raise ValueError('Unknown route guard tool')
    result=run('unshare','--net','/bin/sh','-ec',
               tool+'-restore --wait 5 --noflush && '+tool+' -w 5 -S',
               data=transaction(lines,False))
    expected=state(result)
    if not expected or expected[0] or len(expected[1])!=len(lines):
        raise RuntimeError('Could not validate the secondary route guard.')
    return expected


def check(run,lan,group,inode,clients,marker,*,apply=False,repair=False):
    if repair and not marker.is_file():
        return False
    plans=[]
    for ip6,tool in enumerate(TOOLS):
        lines=policy(ip6,lan,group,inode,clients)
        expected=reference(run,tool,lines)
        current=state(run(tool,'-w','5','-S'))
        if current is not None and not marker.is_file():
            raise RuntimeError('Route guard chain name already in use.')
        if current!=expected:
            # Only recreate a wholly absent, previously owned chain. Never
            # replace or reorder a modified chain during automatic recovery.
            if repair and current is not None:
                return False
            if not (apply or repair):
                return False
            plans.append((tool,transaction(lines,current is not None),expected))
    if apply and plans:
        marker.touch(mode=0o600)
    for tool,data,expected in plans:
        run(tool+'-restore','--wait','5','--noflush',data=data)
        if state(run(tool,'-w','5','-S'))!=expected:
            raise RuntimeError('Secondary route guard verification failed.')
    return True


def remove(run,marker):
    if not marker.is_file():
        return
    for tool in TOOLS:
        if state(run(tool,'-w','5','-S')) is not None:
            run(tool+'-restore','--wait','5','--noflush',data=transaction((),True))
            if state(run(tool,'-w','5','-S')) is not None:
                raise RuntimeError('Could not remove secondary route guard.')
    marker.unlink()
