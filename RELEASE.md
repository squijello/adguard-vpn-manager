# AdGuard VPN Manager 1.0.0

An unofficial Linux desktop controller for the separately installed AdGuard VPN CLI. The application is independent of AdGuard and uses original artwork.

- Choose Fastest available or search locations by city, country or ISO code. Saved results are sorted by estimated latency.
- Switch servers with protection retained throughout the restart. The tray reports tunnel and firewall status while the city is confirmed separately.
- Choose automatic connection at desktop login, optional passwordless controls, LAN access and automatic Tailscale support.
- Upgrade from the beta without removing the package. Quit the old tray interface before installing and reopen the app afterward.

## Installation

Download both attached files to one directory. From that directory run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.0.0_all.deb
```

Open AdGuard VPN Manager from your application menu. Use the setup screen to install the CLI if needed and sign in through the browser.

## Scope and limitations

Use on a trusted single-user Ubuntu 24.04 or compatible Zorin desktop with an AppIndicator host. The account, tunnel and firewall are machine-wide. The guard starts at connection time. Boot, sign-in and intentional disconnects permit ordinary internet access. LAN access and automatic Tailscale exceptions are enabled by default. DNS can use local resolvers. The app verifies IPv4 connectivity over tun0. The automated tests do not establish continuous leak protection on every network.

See the [installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.0/README.md) and [security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.0/SECURITY.md) before use.
