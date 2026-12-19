"""Strict adapter for the manager-owned CLI profile. No shell or network I/O."""
import hashlib
import ipaddress
import json
import re

MODES = ('general', 'selective')
PRESETS = {
    'default': 'AdGuard VPN default',
    '94.140.14.14': 'AdGuard DNS',
    '94.140.14.140': 'AdGuard DNS (non-filtering)',
    '94.140.14.15': 'AdGuard DNS (family)',
    '1.1.1.1': 'Cloudflare',
    '9.9.9.9': 'Quad9',
}
LIMIT = 262144


def domain(value, wildcard=True):
    if not isinstance(value, str) or not value.isascii() or len(value) > 253:
        raise ValueError('Use an ASCII domain or its punycode spelling.')
    host = value.lower()
    labels = (host.removeprefix('*.') if wildcard else host).split('.')
    if (len(labels) < 2 or labels[-1].isdigit() or
            any(not re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', s) for s in labels)):
        raise ValueError('Enter a domain such as example.org or *.example.org without a URL or port.')
    return host


def upstream(value):
    if not isinstance(value, str) or not value.isascii() or '%' in value:
        raise ValueError('Invalid DNS upstream.')
    if value == 'default':
        return value
    # The device identifier is part of the path. Preserve its case and
    # never include the supplied endpoint in a validation error.
    try:
        if value.startswith('tls://'):
            return 'tls://' + domain(value[6:], False)
        if value.startswith('https://'):
            host, _, path = value[8:].partition('/')
            host = domain(host, False)
            if path == 'dns-query' or (host == 'd.adguard-dns.com' and
                    re.fullmatch(r'dns-query/[A-Za-z0-9][A-Za-z0-9_-]{0,127}', path)):
                return 'https://' + host + '/' + path
            raise ValueError
        addr = ipaddress.ip_address(value)
    except ValueError:
        raise ValueError('Enter a DNS server IP, tls://hostname, https://hostname/dns-query '
                         'or the full AdGuard DNS device URL without credentials.') from None
    if addr.is_unspecified or addr.is_multicast or addr.is_loopback or addr.is_link_local:
        raise ValueError('Choose a reachable unicast DNS server.')
    return str(addr)


def validate(data):
    if (not isinstance(data, dict) or set(data) != {'dns', 'system', 'mode', *MODES}
            or data['mode'] not in MODES or type(data['system']) is not bool):
        raise ValueError('Invalid VPN profile.')
    result = dict(data, dns=upstream(data['dns']))
    for mode in MODES:
        values = data[mode]
        if not isinstance(values, list) or len(values) > 200:
            raise ValueError('Each list supports up to 200 domains.')
        result[mode] = sorted(set(map(domain, values)))
        if len(result[mode]) != len(values):
            raise ValueError('Duplicate domain.')
    return result


READ_STEPS = {
    ('config', 'show'): 'DNS configuration',
    ('site-exclusions', 'mode'): 'website mode',
    ('site-exclusions', 'show', '--for-mode', 'general'): 'General list',
    ('site-exclusions', 'show', '--for-mode', 'selective'): 'Selective list',
}


def decode_view(reply):
    """Only a viewer can return a saved baseline. Save responses stay strict."""
    if isinstance(reply, dict) and set(reply) == {'saved'}:
        return validate(reply['saved']), True
    return validate(reply), False


def failure(code, stderr):
    if code == 126:
        return 'Authorization cancelled.'
    if code == 127:
        return 'Authorization was unavailable or denied.'
    # Only relay fixed diagnostics. CLI stderr can contain private domains.
    for line in stderr.splitlines():
        if line in ('Connection changed. Reopen settings.',
                    'Cannot verify the kill switch. Check firewall status before browsing.',
                    'Apply failed. Previous settings and tunnel restored. Kill switch retained.',
                    'Recovery unconfirmed. Kill switch retained. Check VPN status.',
                    'Disconnect before saving settings.',
                    'Profile changed. Reopen settings.',
                    'Could not store acknowledgement. Reopen settings to verify changes.',
                    'Rollback unverified. Check both lists and DNS before reconnecting.',
                    'Save failed. Previous CLI settings restored.',
                    'Another VPN command is running. No change was made.',
                    'Status check did not finish. No change was made.'):
            return line
        for step in READ_STEPS.values():
            if line in (f'AdGuard timed out reading {step}.',
                        f'AdGuard could not read {step}.',
                        f'Unexpected AdGuard response for {step}.'):
                return line
    return 'Could not verify the AdGuard profile.'


def read(cli):
    def lines(*args):
        output = re.sub(r'\x1b\[[0-9;]*m', '', cli(*args))
        return output.split('\n\n> AdGuard VPN v', 1)[0].strip().splitlines()

    for args, step in READ_STEPS.items():
        try:
            parsed = lines(*args)
            if args == ('config', 'show'):
                dns = field(parsed, 'DNS upstream')
                if dns == 'Default (provided by AdGuard VPN)':
                    dns = 'default'
                flag = field(parsed, 'Change system DNS')
                if flag not in ('on', 'off', 'not set'):
                    raise ValueError
                result = dict(dns=upstream(dns), system=flag != 'on')
            elif args == ('site-exclusions', 'mode'):
                current, = parsed
                mode = current.removeprefix('Current exclusion mode is ').lower()
                if mode not in MODES or current != 'Current exclusion mode is ' + mode.upper():
                    raise ValueError
                result['mode'] = mode
            else:
                key = args[-1]
                header, *items = parsed
                if header != 'Exclusions for ' + key.upper() + ' mode:':
                    raise ValueError
                result[key] = [domain(item) for item in items]
        except ValueError:
            raise ValueError(f'Unexpected AdGuard response for {step}.') from None
    return validate(result)


def field(config, name):
    value, = [s.strip().split(':', 1)[1].strip() for s in config if s.strip().startswith(name + ':')]
    return value



def write(cli, old, new, snapshot):
    if old['dns'] != new['dns']:
        cli('config', 'set-dns', new['dns'])
    if old['system'] != new['system']:
        cli('config', 'set-change-system-dns', 'off' if new['system'] else 'on')
    for mode in MODES:
        before, after = set(old[mode]), set(new[mode])
        for action, items in [('remove', before - after), ('add', after - before)]:
            if items:
                cli('site-exclusions', action, '--for-mode', mode, *sorted(items))
    if old['mode'] != new['mode']:
        cli('site-exclusions', 'mode', new['mode'])
    if snapshot() != new:
        raise RuntimeError('CLI did not retain settings.')


def bypass_fingerprint(data):
    """Fingerprint only the normalized, active General list."""
    if data['mode'] != 'general' or not data['general']:
        return None
    return hashlib.sha256(json.dumps(sorted(data['general'])).encode()).hexdigest()


def acknowledged(root, data):
    digest = bypass_fingerprint(data)
    if not digest:
        return False
    try:
        return (root / 'bypass.ack').read_bytes() == digest.encode()
    except OSError:
        return False


def acknowledge(root, data, enabled):
    path = root / 'bypass.ack'
    if not enabled:
        path.unlink(missing_ok=True)
        return
    digest = bypass_fingerprint(data)
    if not digest:
        raise ValueError('No active General exclusions.')
    temp = root / 'bypass.ack.tmp'
    temp.write_bytes(digest.encode())
    temp.replace(path)


def expected(root):
    try:
        return validate(json.loads((root / 'routing.json').read_text()))
    except FileNotFoundError:
        return None


def save(root, cli, previous, requested, snapshot=None):
    if snapshot is None:
        snapshot = lambda: read(cli)
    old, new = validate(previous), validate(requested)
    if new['mode'] == 'selective' and not new['selective']:
        raise ValueError('Add a site before using Selective mode.')
    if snapshot() != old:
        raise RuntimeError('Profile changed. Reopen settings.')
    def commit(value):
        temp = root / 'routing.tmp'
        temp.write_text(json.dumps(value))
        temp.replace(root / 'routing.json')

    # Journal the known state before the first mutation. Interrupted writes
    # cannot pass the next connection check with a partially edited list.
    if expected(root) is None:
        acknowledge(root, old, False)
        commit(old)
    try:
        write(cli, old, new, snapshot)
        # Invalidate before publishing a changed list, even if a later save
        # restores the old domains. DNS-only edits preserve acknowledgement.
        if bypass_fingerprint(old) != bypass_fingerprint(new):
            acknowledge(root, old, False)
        commit(new)
    except Exception:
        try:
            write(cli, snapshot(), old, snapshot)
        except Exception:
            raise RuntimeError('Rollback unverified. Check both lists and DNS before reconnecting.') from None
        raise RuntimeError('Save failed. Previous CLI settings restored.') from None
    return new
