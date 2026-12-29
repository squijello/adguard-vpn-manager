I’ve refreshed the connection screen with an orbital shield and grouped the connection status, location and kill switch details together.

Settings has new icons, and the dialogs have a little more room. The manager still follows your desktop theme. The tray indicators and VPN behaviour are unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.3_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.3/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.3/SECURITY.md)
