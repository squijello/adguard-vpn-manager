Account details is available while the VPN is disconnected. Hover over the disabled row while connected to see why. Opening the page checks AdGuard directly and never disconnects the VPN.

This update removes the subscription cache from 1.4.2. Your existing passwordless permissions stay the same. Signing out still requires administrator approval.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.3_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.3/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.3/SECURITY.md)
