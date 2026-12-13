"""Unprivileged checks for stable manager releases."""
import json
import os
import re
import subprocess
import tempfile
import time

REPO = 'squijello/adguard-vpn-manager'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
RELEASES = f'https://github.com/{REPO}/releases/tag/v'
DAY = 86400


def version(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,6}){2}', value):
        return tuple(map(int, value.split('.')))
    return ()


def latest():
    return release()["tag_name"][1:]


def release():
    result = subprocess.run(
        ['/usr/bin/curl', '-q', '-fsS', '--max-time', '10', '--max-filesize', '262144',
         '--user-agent', 'AdGuard-VPN-Manager', API],
        check=True, stdout=subprocess.PIPE, timeout=12, stdin=subprocess.DEVNULL)
    data = json.loads(result.stdout)
    if isinstance(data, dict) and data.get('draft') is False and data.get('prerelease') is False:
        tag = data.get('tag_name')
        if isinstance(tag, str) and tag.startswith('v') and version(tag[1:]):
            return data
    raise ValueError('Expected a stable GitHub release')


def check(path, installed):
    now = int(time.time())
    try:
        record = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        record = {}
    if not isinstance(record, dict):
        record = {}
    previous = record.get('checked')
    candidate = record.get('version')
    if not version(candidate):
        candidate = ''
    if type(previous) is not int or not 0 <= now - previous < DAY:
        try:
            candidate = latest()
        except (OSError, ValueError, subprocess.SubprocessError, RecursionError):
            # Keep a known offer if GitHub is unavailable.
            pass
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
            json.dump(dict(checked=now, version=candidate), out)
        os.replace(out.name, path)
    return candidate if version(candidate) > version(installed) else ''


def release_notes(target):
    data = release()
    if data['tag_name'] != 'v'+target:
        raise ValueError('Release changed')
    notes = data.get('body') or ''
    if not isinstance(notes,str):
        raise ValueError('Invalid notes')
    return notes.split('## Installation')[0].strip()[:650]
