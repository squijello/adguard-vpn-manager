Close the window from Settings or Account details and the next time you open AdGuard VPN Manager, you’ll see the main connection screen.

If you’d like to return to the page you’re on, minimize the window instead. Neither action disconnects the VPN.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.7_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.7/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.7/SECURITY.md)
