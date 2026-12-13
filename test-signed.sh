#!/bin/bash
set -euo pipefail
version=$(cat VERSION)
file="dist/adguard-vpn-manager_${version}_all.deb"
dpkg-deb -x "$file" staging
curl -fsSL --max-time 90 "$(python3 -c 'import upgrade; print(upgrade.verifier_url())')" -o verifier.deb
export PYTHONPATH="$PWD/staging/usr/lib/avm"
cp "$file" candidate.deb
python3 - <<'PY'
from pathlib import Path
import subprocess,sys,tempfile
sys.path.pop(0)
import upgrade as u
parts=[Path(name).read_bytes() for name in ('candidate.deb','dist/provenance.json','verifier.deb')]
version=Path('VERSION').read_text().strip()
with tempfile.TemporaryDirectory() as folder:
    u.verify(Path(folder),version,parts)
print('Unprivileged signature check passed')
Path('transfer').write_bytes(u.encode(parts))
parts[0]+=b'changed'
with tempfile.TemporaryDirectory() as folder:
    try:
        u.verify(Path(folder),version,parts)
    except subprocess.CalledProcessError:
        print('Tampered package rejected')
    else:
        raise RuntimeError('Accepted modified package')
PY
curl -fsSL --max-time 45 https://github.com/squijello/adguard-vpn-manager/releases/download/v1.0.2/adguard-vpn-manager_1.0.2_all.deb -o previous.deb
echo 'dab3a68595510edeb126aa05a553c76c71e39d3e13e4d84f5ac8366e1c3f05d3  previous.deb' | sha256sum -c -
sudo apt-get update -qq
sudo apt-get install -y ./previous.deb
sudo /usr/lib/avm/access allow
sudo install -d -m 755 /var/lib/avm-test
sudo install -m 644 staging/usr/lib/avm/{updates.py,upgrade.py,trusted-root.jsonl} /var/lib/avm-test/
sudo /usr/bin/python3 -I /var/lib/avm-test/upgrade.py "$version" < transfer
test "$(dpkg-query -W -f='${Version}' adguard-vpn-manager)" = "$version"
sudo test -f "/etc/polkit-1/rules.d/49-avm-control-$(id -u).rules"
echo "Verified signed in-place upgrade to $version"
