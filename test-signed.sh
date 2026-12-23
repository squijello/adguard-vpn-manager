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
# Run the installed stable verifier with its own trust roots and permissions.
read -r digest previous < <(tail -1 tests/upgrades.sha256)
stable=${previous#*_}
stable=${stable%_all.deb}
curl -fsSL --retry 2 --max-time 45 "https://github.com/squijello/adguard-vpn-manager/releases/download/v$stable/$previous" -o "$previous"
echo "$digest  $previous" | sha256sum -c -
sudo apt-get install -y "./$previous"
test "$(dpkg-query -W -f='${Version}' adguard-vpn-manager)" = "$stable"
/usr/bin/python3 -I - <<'PY'
from pathlib import Path
import sys,tempfile
sys.path.insert(0,'/usr/lib/avm')
import upgrade
with tempfile.TemporaryDirectory() as folder, open('transfer','rb') as stream:
    upgrade.verify(Path(folder),Path('VERSION').read_text().strip(),upgrade.receive(stream))
PY
sudo /usr/bin/python3 -I /usr/lib/avm/upgrade.py "$version" < transfer
test "$(dpkg-query -W -f='${Version}' adguard-vpn-manager)" = "$version"
sudo test -f "/etc/polkit-1/rules.d/49-avm-control-$(id -u).rules"
echo "Verified signed upgrade using installed $stable updater to $version"
