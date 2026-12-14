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
START_OR_RESUME = 6 * 3600


class ReleaseSchedule:
    """Called on settled monitor events in the GTK thread."""
    def __init__(self):
        self.next_poll = 0
        self.sleep_time = None

    def due(self):
        if self.next_poll is None:
            return None
        # Linux BOOTTIME includes suspend time, MONOTONIC excludes it.
        # Sampling only here keeps a wake pending while networking settles.
        now = time.monotonic()
        slept = time.clock_gettime(time.CLOCK_BOOTTIME) - now
        wake = self.sleep_time is None or slept - self.sleep_time >= 0.5
        if not wake and now < self.next_poll:
            return None
        self.sleep_time = slept
        self.next_poll = None
        return START_OR_RESUME if wake else DAY

    def finished(self):
        self.next_poll = time.monotonic() + 3600



def version(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,6}){2}', value):
        return tuple(map(int, value.split('.')))
    return ()


def newer(target, installed):
    # Only the installed Debian package may be a release candidate.
    # Stable GitHub tags and download targets still use the strict parser.
    candidate = version(target)
    if not candidate or not isinstance(installed, str):
        return False
    number, marker, suffix = installed.partition('~')
    current = version(number)
    if not current:
        return False
    if marker:
        return bool(re.fullmatch(r'rc[1-9][0-9]{0,5}', suffix)) and candidate >= current
    return candidate > current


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


def check(path, installed, interval=DAY, *, manual=False):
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
    if manual or type(previous) is not int or not 0 <= now - previous < interval:
        try:
            candidate = latest()
        except (OSError, ValueError, subprocess.SubprocessError, RecursionError):
            if manual:
                raise
            # Keep a known offer if GitHub is unavailable.
            pass
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
            json.dump(dict(checked=now, version=candidate), out)
        os.replace(out.name, path)
    return candidate if newer(candidate, installed) else ''


def release_notes(target):
    data = release()
    if data['tag_name'] != 'v'+target:
        raise ValueError('Release changed')
    notes = data.get('body') or ''
    if not isinstance(notes,str):
        raise ValueError('Invalid notes')
    return format_notes(notes)


def format_notes(notes):
    """Present the release summary as plain paragraphs and hanging bullets."""
    blocks = []
    size = 0
    for raw in notes.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(('```', '~~~')):
            break
        heading = re.match(r'^#{1,6}\s+(.+)', line)
        if heading:
            line = heading[1].strip()
            if re.match(r'(?i)^(install(?:ation)?|upgrade|scope and limitations|security notes)\b', line):
                break
            if re.match(r'(?i)^(?:adguard )?vpn manager\s+v?[0-9]', line):
                continue
        line = re.sub(r'^[-*+]\s+', '• ', line)
        line = re.sub(r'\[([^\]\n]{1,256})\]\([^)]{1,2048}\)', r'\1', line)
        line = line.replace('**', '').replace('__', '').replace('`', '').replace('\x00','').strip()
        if not line or line in ('---','***'):
            continue
        # Keep complete entries and bound widget count for remote content.
        if len(blocks) >= 32 or size + len(line) > 6000:
            blocks.append('More details are available in the full release notes.')
            break
        blocks.append(line)
        size += len(line)
    return '\n\n'.join(blocks)
