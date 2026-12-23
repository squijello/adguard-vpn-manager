Settings now fits in the window without scrolling when there’s enough room. The window stays the same size as you move between views.

On smaller displays, the scrollbar sits beside the controls so it won’t cover the switches or arrows.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.2_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.2/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.2/SECURITY.md)
