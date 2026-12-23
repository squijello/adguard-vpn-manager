If you lose a protected VPN connection, the manager now waits for the network to return and gives AdGuard a chance to recover. If the tunnel stays down, it retries your selected location with both kill switch filters in place.

You’ll get a desktop notification if the manager loses confirmation of your connection or protection, and another when it verifies both again. Notifications don’t include your IP address or location.

Recovery works with the interface closed. Choosing Disconnect cancels it. Connections with the kill switch off are left alone.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.6.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.6.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.6.0/SECURITY.md)
