#!/usr/bin/python3 -I
"""Signed manager upgrades. The privileged entry point takes no paths or URLs."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path.insert(0, str(HERE))
import updates

PACKAGE = 'adguard-vpn-manager'
ROOTS = HERE/'trusted-root.jsonl'
LIMITS = (2**21, 2**20, 64*2**20)
GH = '2.107.0'
DIGESTS = {
    'amd64':'eef63efde703127117947baa68b4b21d29b3959a839a5ff131bcbad5e1967ba2',
    'arm64':'5bfb8243c06d2ae01f7370ebe8d04cac4ff76c46e9b0348e57489eb4415151c5',
    '386':'ddc0f3b33470c8352d4b78494d928d48b8b49164c8bd23dac5ef3f73936e4194',
    'armv6':'d52be457e21092162d307e4ea91c6eb4bed85b50e6a6d1bd7fc56e94b3fd4bc6',
}
ENV = dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME='/nonexistent', LC_ALL='C',
           GH_NO_UPDATE_NOTIFIER='1', GH_PROMPT_DISABLED='1')


def command(*args, **kwargs):
    return sp.run(args, check=True, stdin=sp.DEVNULL, stdout=sp.PIPE,
                  env=ENV, text=True, **kwargs).stdout.strip()


def architecture():
    arch = command('/usr/bin/dpkg','--print-architecture')
    arch = {'i386':'386','armhf':'armv6'}.get(arch,arch)
    if arch not in DIGESTS:
        raise ValueError('Unsupported verifier architecture')
    return arch


def verifier_url():
    return f'https://github.com/cli/cli/releases/download/v{GH}/gh_{GH}_linux_{architecture()}.deb'


def validate_target(target, installed):
    if not updates.version(installed) or updates.version(target) <= updates.version(installed):
        raise ValueError('Expected a newer stable version')


def fetch(url, limit):
    return sp.run(['/usr/bin/curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
                   '--max-time','90','--max-filesize',str(limit),url],check=True,
                  timeout=95,stdin=sp.DEVNULL,stdout=sp.PIPE).stdout


def download(target):
    validate_target(target, (HERE/'VERSION').read_text().strip())
    base = f'https://github.com/{updates.REPO}/releases/download/v{target}/'
    urls = [base+f'{PACKAGE}_{target}_all.deb', base+'provenance.json', verifier_url()]
    return [fetch(url,limit) for url,limit in zip(urls,LIMITS)]


def encode(parts):
    return b''.join(len(part).to_bytes(4,'big')+part for part in parts)


def receive(stream):
    parts = []
    for limit in LIMITS:
        size = int.from_bytes(stream.read(4),'big')
        if not 0 < size <= limit:
            raise ValueError('Invalid update size')
        part = stream.read(size)
        if len(part) != size:
            raise ValueError('Incomplete download')
        parts.append(part)
    return parts


def verify(folder, target, parts):
    package, bundle, tool = parts
    if hashlib.sha256(tool).hexdigest() != DIGESTS[architecture()]:
        raise ValueError('Unexpected GitHub CLI checksum')
    deb = folder/f'{PACKAGE}_{target}_all.deb'
    proof = folder/'provenance.json'
    archive = folder/'gh.deb'
    for path, data in [(deb,package),(proof,bundle),(archive,tool)]:
        path.write_bytes(data)
        path.chmod(0o644)
    command('/usr/bin/dpkg-deb','-x',archive,folder/'tool',timeout=30)
    # No user-supplied environment, credentials, configuration or trust roots.
    command(folder/'tool/usr/bin/gh','attestation','verify',deb,
            '--repo',updates.REPO,'--bundle',proof,'--custom-trusted-root',ROOTS,
            '--signer-workflow',updates.REPO+'/.github/workflows/build.yml',
            '--source-ref','refs/heads/main','--deny-self-hosted-runners',
            timeout=35,cwd=folder)
    for name, expected in [('Package',PACKAGE),('Version',target),('Architecture','all')]:
        if command('/usr/bin/dpkg-deb','-f',deb,name) != expected:
            raise ValueError('Package metadata mismatch')
    return deb


def installed_version():
    status = command('/usr/bin/dpkg-query','-W','-f=${Status} ${Version}',PACKAGE)
    prefix = 'install ok installed '
    if not status.startswith(prefix):
        raise ValueError('Manager is not fully installed')
    return status[len(prefix):]


def install(target, stream):
    validate_target(target, installed_version())
    parts = receive(stream)
    with tempfile.TemporaryDirectory(dir='/var/lib') as directory:
        deb = verify(Path(directory),target,parts)
        validate_target(target, installed_version())
        command('/usr/bin/dpkg','--no-act','--install',deb)
        command('/usr/bin/dpkg','--refuse-downgrade','--install',deb)
        if installed_version()!=target:
            raise RuntimeError('Installation did not complete')


if __name__ == '__main__':
    if os.geteuid()!=0 or len(sys.argv)!=2:
        sys.exit('Administrator approval required')
    os.chdir('/')
    os.umask(0o022)
    install(sys.argv[1],sys.stdin.buffer)
