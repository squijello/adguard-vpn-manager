The DNS and website exclusions button now shows “Reading settings…” instead of a spinner if loading takes longer than 400 milliseconds. Fast reads open the dialog without changing the label.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.3.1_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.3.1/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.3.1/SECURITY.md)
