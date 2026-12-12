"""Shared preflight and administrator-only migration of the standard CLI path."""
import ctypes
import hashlib
import os
from pathlib import Path
import stat
import tempfile

CLI = '/usr/local/bin/adguardvpn-cli'
VENDOR = Path('/opt/adguardvpn_cli')
NAME = 'adguardvpn-cli'
# Linux 1.7.12. Only admit reviewed binary content, even with admin consent.
REVIEWED = '69abfcc6ca2e0c80236f59d06ca565ab59edfca912ceba3eab401c93a890f683'


def trusted_path(path):
    """Check each path component, including parents of a symlink target."""
    for part in (*reversed(path.parents), path):
        st = part.lstat()
        if st.st_uid or (not stat.S_ISLNK(st.st_mode) and st.st_mode & 0o022):
            raise RuntimeError(f'Administrator ownership and restricted writes required for {part}')
        if stat.S_ISLNK(st.st_mode):
            if part != path:
                raise RuntimeError(f'Unexpected directory link: {part}')
            target = part.readlink()
            if not target.is_absolute():
                target = part.parent / target
            if '..' in target.parts or target.is_symlink():
                raise RuntimeError(f'Unsupported CLI link: {part}')
            trusted_path(target)


def check_cli():
    binary = Path(CLI)
    trusted_path(binary)
    if not binary.is_file() or not os.access(binary,os.X_OK):
        raise RuntimeError('AdGuard CLI is not executable.')


def candidate():
    """Only the final vendor directory and its executable may need repair."""
    link = Path(CLI)
    trusted_path(link.parent)
    trusted_path(VENDOR.parent)
    if (link.lstat().st_uid or not link.is_symlink() or
            link.readlink() != VENDOR / NAME or not stat.S_ISDIR(VENDOR.lstat().st_mode)):
        raise RuntimeError('Unexpected CLI installation path. Administrator review required.')
    allowed = {NAME, NAME + '.sig', 'bash-completion.sh'}
    if any(f.name not in allowed or not stat.S_ISREG(f.lstat().st_mode) for f in VENDOR.iterdir()):
        raise RuntimeError('Unexpected files in the CLI directory. Administrator review required.')
    binary = VENDOR / NAME
    st = binary.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not st.st_mode & 0o111:
        raise RuntimeError('Expected a single regular CLI executable.')
    return binary


def preflight():
    link = Path(CLI)
    if not link.exists() and not link.is_symlink():
        if VENDOR.exists() or VENDOR.is_symlink():
            raise RuntimeError('Incomplete CLI installation in /opt. Administrator review required.')
        return 'missing'
    try:
        check_cli()
    except RuntimeError:
        candidate()
        return 'review'
    return 'ready'


def read_binary():
    path = candidate()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as src:
        st = os.fstat(src.fileno())
        limit = 64 * 1024 * 1024
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not 0 < st.st_size <= limit:
            raise RuntimeError('Invalid CLI file.')
        data = src.read(limit + 1)
    if hashlib.sha256(data).hexdigest() != REVIEWED:
        raise RuntimeError('This CLI build is not approved for automatic migration. No changes made.')
    return data


def exchange(left, right):
    # Both paths stay present throughout. No copy/delete fallback on unsupported filesystems.
    swap = ctypes.CDLL(None, use_errno=True).renameat2
    if swap(-100, os.fsencode(left), -100, os.fsencode(right), 2):
        raise OSError(ctypes.get_errno(), 'Atomic installation failed. Old CLI retained.')


def secure_cli():
    if os.geteuid() or preflight() != 'review':
        raise RuntimeError('Expected an administrator and a CLI requiring migration.')
    data = read_binary()
    archive = Path(tempfile.mkdtemp(prefix='.avm-before-', dir=VENDOR.parent))
    stage = archive / VENDOR.name
    target = stage / NAME
    try:
        stage.mkdir(mode=0o700)
        with target.open('xb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        target.chmod(0o755)
        stage.chmod(0o755)
        if hashlib.sha256(target.read_bytes()).hexdigest() != REVIEWED:
            raise RuntimeError('Staged CLI verification failed.')
        exchange(stage, VENDOR)
    except Exception:
        target.unlink(missing_ok=True)
        if stage.exists():
            stage.rmdir()
        archive.rmdir()
        raise
    check_cli()
    print(archive, flush=True)
