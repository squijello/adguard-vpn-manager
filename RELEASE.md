Account details now recognizes the Linux CLI’s email, subscription, device limit and expiration date. It checks AdGuard when you open the page and shows saved details with a timestamp if the same account is confirmed but subscription lookup fails.

If the lookup only succeeds while disconnected, open Account details once while already disconnected to save a copy. The manager never disconnects to refresh these details.

To add account viewing to an existing passwordless grant, choose Settings → Passwordless controls → Allow and restart the interface. Any app in that active local session can then read the full email and subscription. Signing out still requires administrator approval.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.2_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.2/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.2/SECURITY.md)
