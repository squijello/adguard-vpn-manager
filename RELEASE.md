If you tend to use the same few locations, click the star beside each one. Your favourites stay just below Fastest available. Starring a city won’t change your connection.

Open Settings → Connection details to see how long the current tunnel has been running and how much data it’s transferred. No usage history is saved.

If you need help troubleshooting, you can preview a short diagnostic report before saving it. It leaves out your location, IP address, account, DNS settings, website lists and traffic totals. Nothing is sent automatically.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. A running tunnel stays up while the interface and firewall monitor restart.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.7.0/SECURITY.md)
