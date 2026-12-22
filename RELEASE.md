While the app checks internet access through the VPN, you can now see whether the kill switch is active, off or unverified.

If the firewall table is present but the app can’t verify its rules, the connection screen shows “Kill switch unverified”. This update changes the status display only. Firewall rules and VPN behaviour are unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.8_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.8/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.8/SECURITY.md)
