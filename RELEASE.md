Settings now includes post-quantum encryption and a dedicated Account details page. The connection screen stays the same.

Changing encryption while connected asks before reconnecting and keeps the kill switch in place during the change. Installing the update leaves your current setting alone.

Open Account details to see the information AdGuard provides, manage your account or sign out after disconnecting. Your email stays hidden until you choose Reveal.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.0/SECURITY.md)
