The light theme now has a pale blue-grey background and the dark theme has a near-black background. Primary buttons have a cleaner edge and show a focus ring when you navigate with the keyboard.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.5_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.5/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.5/SECURITY.md)
