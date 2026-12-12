"""Desktop-only setup. Read preferences and hints, never credentials."""
import json
from pathlib import Path
import re
import subprocess as sp

LEGACY='adguard-vpn-login.service'


def valid_city(city):
    return isinstance(city,str) and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9 .,'()-]{0,62}",city))


def preferences(path, auto):
    if not path.exists():
        # Older versions could enable startup without creating avm.json.
        return {'city':'Toronto','guard':True} if auto.exists() else {}
    try:
        prefs=json.loads(path.read_text())
    except (UnicodeError, json.JSONDecodeError):
        return {}
    if not isinstance(prefs,dict) or type(prefs.get('guard')) is not bool:
        return {}
    if prefs.get('lan','on') not in ('on','off') or prefs.get('tailscale','auto') not in ('auto','off'):
        return {}
    return prefs if valid_city(prefs.get('city')) else {}


def legacy_city(script):
    if not script.is_file() or script.stat().st_size>65536:
        return ''
    try:
        text=script.read_text()
    except (OSError,UnicodeError):
        return ''
    match=re.search(r'/usr/local/bin/adguardvpn-cli connect -4 -l ([A-Za-z][A-Za-z .-]{0,62}) -y\b',text)
    return match[1] if match else ''


def startup_enabled(config):
    if not (config/'systemd/user'/LEGACY).exists():
        return False
    state=sp.run(['/usr/bin/systemctl','--user','is-enabled',LEGACY],
                 capture_output=True,text=True,timeout=5)
    if state.stdout.strip() not in ('enabled','disabled','enabled-runtime','masked'):
        raise RuntimeError('Cannot verify the old login service. Check your desktop session and try again.')
    return state.stdout.strip() in ('enabled','enabled-runtime')


def disable_startup(config):
    if startup_enabled(config):
        sp.run(['/usr/bin/systemctl','--user','disable',LEGACY],
               capture_output=True,check=True,timeout=10)
        if startup_enabled(config):
            raise RuntimeError('The previous login service is still enabled.')


FINGERPRINT = '28645AC9776EC4C00BCE2AFC0FE641E7235E2EC6'


def verify_signature():
    """Use the desktop account for network access and parsing untrusted signatures."""
    import tempfile
    import cli_trust
    data = cli_trust.read_binary()
    signature = cli_trust.VENDOR / (cli_trust.NAME + '.sig')
    if signature.is_symlink() or not signature.is_file() or signature.stat().st_size > 65536:
        raise RuntimeError('Missing or invalid AdGuard signature.')
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'cli'
        binary.write_bytes(data)
        gpg = ['/usr/bin/gpg','--no-options','--homedir',tmp,'--batch','--no-tty']
        fetch = sp.run([*gpg,'--keyserver','hkps://keys.openpgp.org','--recv-key',FINGERPRINT],
                       timeout=35,capture_output=True)
        if fetch.returncode:
            raise RuntimeError('Could not fetch the AdGuard signing key. Check connectivity and retry.')
        result = sp.run([*gpg,'--no-auto-key-retrieve','--status-fd=1','--verify',str(signature),str(binary)],
                        timeout=15,capture_output=True)
        valid = [line.split()[2:3] for line in result.stdout.splitlines()
                 if line.startswith(b'[GNUPG:] VALIDSIG ')]
        if result.returncode or valid != [[FINGERPRINT.encode()]]:
            raise RuntimeError('AdGuard signature verification failed. No changes made.')
