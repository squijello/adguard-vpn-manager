#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
version=$(cat VERSION)
dpkg --validate-version "$version"
mkdir -p dist
root=$(mktemp -d)
chmod 755 "$root"
trap 'rm -rf "$root"' EXIT
install -Dm644 LICENSE "$root/usr/share/doc/adguard-vpn-manager/LICENSE"
install -Dm644 COPYRIGHT "$root/usr/share/doc/adguard-vpn-manager/copyright"
install -Dm644 SECURITY.md "$root/usr/share/doc/adguard-vpn-manager/SECURITY.md"
install -Dm755 backend.py "$root/usr/lib/avm/backend"
install -Dm755 account_view.py "$root/usr/lib/avm/account-view"
install -Dm755 profile_view.py "$root/usr/lib/avm/profile-view"
install -Dm755 control.py "$root/usr/lib/avm/control"
install -Dm755 access.py "$root/usr/lib/avm/access"
install -Dm755 upgrade.py "$root/usr/lib/avm/upgrade.py"
gh attestation trusted-root > "$root/usr/lib/avm/trusted-root.jsonl"
test -s "$root/usr/lib/avm/trusted-root.jsonl"
install -Dm644 io.github.squijello.avm.policy "$root/usr/share/polkit-1/actions/io.github.squijello.avm.policy"
install -Dm644 onboarding.py "$root/usr/lib/avm/onboarding.py"
install -Dm644 cli_trust.py "$root/usr/lib/avm/cli_trust.py"
install -Dm644 locations.py "$root/usr/lib/avm/locations.py"
install -Dm644 icons/orbit.svg "$root/usr/lib/avm/orbit.svg"
install -Dm644 connection.py recovery.py guard_events.py route_guard.py dialogs.py gtk_smoke.py cli_settings.py vpn_profile.py profile_ui.py updates.py VERSION -t "$root/usr/lib/avm"
install -Dm755 manager.py "$root/usr/bin/avm"
app_id=io.github.squijello.VpnManager
for icon in icons/avm*.svg; do
    install -Dm644 "$icon" "$root/usr/share/icons/hicolor/scalable/apps/$app_id${icon#icons/avm}"
done
install -Dm644 -t "$root/lib/systemd/system" avm.slice avm-tunnel.service avm-guard.service
mkdir -p "$root/DEBIAN" "$root/usr/share/applications"
cat > "$root/usr/share/applications/$app_id.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=AdGuard VPN Manager
Icon=$app_id
StartupWMClass=$app_id
Comment=Unofficial desktop controls for AdGuard VPN CLI
Exec=/usr/bin/avm
Categories=Network;GTK;
Terminal=false
TryExec=/usr/bin/avm
DESKTOP
cat > "$root/DEBIAN/control" <<CONTROL
Package: adguard-vpn-manager
Version: $version
Architecture: all
Section: net
Priority: optional
Maintainer: VPN Manager contributors <squijello@users.noreply.github.com>
Depends: gpg, dirmngr, librsvg2-common, python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-ayatanaappindicator3-0.1, pkexec, polkitd, curl, ca-certificates, iproute2, nftables, iptables, systemd
Description: Unofficial GTK desktop manager for AdGuard VPN CLI
 Uses a dedicated systemd slice and optional nftables output filter.
CONTROL
cat > "$root/DEBIAN/prerm" <<'REMOVE'
#!/bin/sh
set -eu
if [ "$1" = remove ]; then
    rm -f /etc/polkit-1/rules.d/49-avm-control-[0-9]*.rules
fi
if [ "$1" = remove ] && [ -d /run/systemd/system ]; then
    systemctl stop avm-guard.service
    rm -f /run/avm/reconnect
    systemctl stop avm-tunnel.service
    /usr/lib/avm/backend remove-secondary
    rm -f /run/avm/guard.armed
    tables=$(nft list tables)
    if echo "$tables" | grep -Fxq 'table inet avm_guard'; then
        nft delete table inet avm_guard
    fi
    systemctl stop avm.slice
fi
REMOVE
cat > "$root/DEBIAN/postinst" <<'INSTALL'
#!/bin/sh
set -eu
/usr/lib/avm/backend secure-profile
if [ -d /run/systemd/system ]; then
    systemctl daemon-reload
    if [ -n "${2:-}" ] && dpkg --compare-versions "$2" lt 1.6.0; then
        /usr/lib/avm/backend adopt-session
    else
        /usr/lib/avm/backend adopt-guard
    fi
fi
INSTALL
chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
file="adguard-vpn-manager_$version"_all.deb
dpkg-deb --root-owner-group --build "$root" "dist/$file"
cd dist
dpkg-deb --contents "$file"
sha256sum "$file" > SHA256SUMS
sha256sum -c SHA256SUMS
