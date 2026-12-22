The kill switch now checks outgoing traffic twice. If another program removes the manager’s nftables table, a separate IPv4 and IPv6 filter keeps blocking direct connections while the manager restores it.

The manager listens for firewall removal and still checks once a second in case it misses the event. Your LAN and Tailscale choices still apply. Disconnecting deliberately releases both filters.

This requires legacy iptables kernel support. The app checks both filters before starting a protected connection. If verification fails, check the firewall before browsing. See the security notes below for exceptions and limitations.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.5.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.5.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.5.0/SECURITY.md)
