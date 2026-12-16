Settings has more space between controls, aligned navigation rows and a smaller footer with the version beside Check for updates.

The window opens taller when space permits. On shorter displays, Settings scrolls within the window. Switching pages keeps the same window size.

This update leaves your VPN configuration and permissions unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.1_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.1/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.1/SECURITY.md)
