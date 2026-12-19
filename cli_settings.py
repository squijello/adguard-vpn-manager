"""AdGuard CLI read transport and output decoding. No GUI or tunnel policy."""
from datetime import date
import re
import subprocess as sp
import time

from cli_trust import CLI
import vpn_profile

ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')


def read(command, timeout, root, env, check_cli, try_lock, *, viewer=False):
    """Serialize identical CLI reads across helpers without taking the VPN lock."""
    step = vpn_profile.READ_STEPS[command]
    deadline = time.monotonic() + timeout
    # Names come only from the fixed read allowlist. No settings data is stored.
    name = 'read-' + '-'.join(command) + '.lock'
    with (root / name).open('a') as lock:
        while not try_lock(lock):
            if time.monotonic() >= deadline:
                raise sp.TimeoutExpired(command, timeout)
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        # Only the interactive viewer may wait out an in-flight monitor query
        # and still get a full execution budget. Never extend a control operation.
        if viewer:
            deadline = time.monotonic() + timeout
        for attempt in range(2):
            check_cli()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise sp.TimeoutExpired(command, timeout)
            # A connected CLI can take over 25 seconds. Reserve at most ten
            # seconds for recovery instead of halving the usual 45-second limit.
            budget = remaining if attempt else remaining - min(10, remaining / 2)
            try:
                reply = sp.run([CLI, *command], input='', capture_output=True,
                               text=True, env=env, timeout=budget)
            except sp.TimeoutExpired:
                if attempt:
                    raise
            else:
                if reply.returncode == 0 and reply.stdout.strip():
                    return reply.stdout.strip()
                if attempt:
                    raise RuntimeError(f'AdGuard could not read {step}.')
            # Only repeat a failed read. Discard partial output from either stream.
            time.sleep(min(0.5, max(0, deadline - time.monotonic())))


def options(raw, required):
    values = {}
    for line in ANSI.sub('', raw).splitlines():
        name, sep, value = line.partition(':')
        name = name.strip()
        if sep and name in required:
            if name in values:
                raise RuntimeError('Ambiguous CLI settings.')
            values[name] = value.strip().lower()
    return values


def quantum(output):
    raw = ANSI.sub('', output)
    values = re.findall(r'(?im)^[ \t]*post[- ]quantum(?: cryptography| encryption)?:[ \t]*(on|off|enabled|disabled|default \((?:on|off)\))[ \t]*$', raw)
    if len(values) != 1:
        raise RuntimeError('Cannot verify post-quantum encryption with this CLI.')
    value = values[0].lower()
    return {'enabled':'on', 'disabled':'off', 'default (on)':'on', 'default (off)':'off'}.get(value, value)


def license_fields(output, returncode):
    raw = ANSI.sub('', output)
    failed = returncode != 0 or 'failed to get license information' in raw.lower()
    result = {}
    for line in raw.splitlines():
        line = line.strip()
        plan = re.fullmatch(r'You are using the (premium|free|unlimited|limited|trial|paid) version', line, re.I)
        if plan:
            result['subscription'] = plan[1].capitalize()
            continue
        devices = re.fullmatch(r'Up to ([1-9][0-9]{0,3}) devices? simultaneously', line, re.I)
        if devices:
            result['devices'] = devices[1]
            continue
        expiry = re.fullmatch(r'Your subscription is valid until ([0-9]{4}-[0-9]{2}-[0-9]{2})', line, re.I)
        if expiry:
            try:
                result['expires'] = date.fromisoformat(expiry[1]).isoformat()
            except ValueError:
                pass
            continue
        login = re.fullmatch(r'Logged in as\s+([^\s]+)', line, re.I)
        if login:
            line = 'Email: ' + login[1]
        name, _, value = line.partition(':')
        name, value = name.strip().lower(), value.strip()
        name = name.removeprefix('your ').removeprefix('adguard vpn ')
        if not value or not value.isprintable():
            continue
        if name in ('email','e-mail','account','account email','user email','user','logged in as','login','email address'):
            if len(value) <= 254 and re.fullmatch(r'[^\s@]+@[^\s@]+', value):
                result['email'] = value
        elif name in ('type','license type','subscription type','subscription','license','plan'):
            if value.lower() in ('free','limited','unlimited','premium','paid','trial','adguard vpn unlimited','adguard vpn free'):
                result['subscription'] = value
        elif name in ('status','license status','subscription status'):
            if value.lower() in ('active','valid','expired','inactive','cancelled','canceled','suspended'):
                result['status'] = value
        elif name in ('expires','expiration date','expires on','valid until','expiry date','license expires','subscription expires','expiration','subscription expiration date','license expiration date','expires at'):
            if len(value)<=48 and re.fullmatch(r'[A-Za-z0-9 ,.:/+\-]+',value):
                result['expires'] = value
    if failed:
        return {'email': result['email']} if 'email' in result else {}
    return result


CONNECTED = re.compile(r'(?im)^[ \t]*Connected to (.+?) in TUN mode, running on tun0[ \t]*$')


def status_fields(status):
    status = ANSI.sub('', status)
    match = CONNECTED.search(status)
    update = re.search(r'AdGuard VPN v([\d.]+) is now available', status)
    if match:
        mode = 'online'
    elif 'not logged in' in status.lower() or 'please log in' in status.lower():
        mode = 'login'
    elif 'disconnected' in status.lower() or 'not connected' in status.lower():
        mode = 'offline'
    elif not status.strip() or 'connecting' in status.lower():
        return {'mode': 'checking'}
    else:
        raise RuntimeError('Unrecognized AdGuard status. Check the manager profile in Terminal.')
    return dict(mode=mode, city=match[1] if match else '', update=update[1] if update else '')
