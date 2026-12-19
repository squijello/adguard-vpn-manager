While connected, DNS and website exclusions opens your saved profile when available, even after you restart the interface. A notice identifies saved settings. The manager checks live values before applying changes.

The manager no longer loads your DNS profile at startup. If you have no saved profile or the VPN is disconnected, opening the editor still needs a live response from AdGuard. A slow encryption check now has a separate wait limit so it cannot use up the editor’s entire read timeout.

This update also improves handling of delayed replies and separates CLI parsing from the VPN controls.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.6_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.6/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.6/SECURITY.md)
