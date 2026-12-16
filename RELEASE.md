Hover over a setting or its label to see what it does. Tooltips explain why controls are unavailable and update as your VPN connection changes.

The DNS and website editor also explains which sites a change affects and whether saving will reconnect the VPN.

This update leaves your VPN configuration, permissions and window layout unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.4_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.4/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.4/SECURITY.md)
