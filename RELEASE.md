The manager now checks both firewall layers before showing the kill switch as active. If a backup chain goes missing, it can restore it while the primary filter is verified.

A stalled VPN can now trigger recovery even when you haven’t changed networks. If the IP check fails, the manager also checks GitHub through the tunnel before deciding whether to reconnect. Automatic recovery still applies only to previously verified, protected sessions.

This update also checks saved DNS and website settings before an automatic reconnect, keeps your previous destination after a failed switch and warns you if desktop monitoring stops.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.1_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.1/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.1/SECURITY.md)
