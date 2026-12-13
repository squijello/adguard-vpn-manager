# AdGuard VPN Manager 1.0.3

An unofficial Linux desktop controller for the separately installed AdGuard VPN CLI. The application is independent of AdGuard and uses original artwork.

- Review future updates inside the application, approve a signed package and restart the interface automatically. The VPN tunnel stays running during a normal upgrade.
- The manager checks signed GitHub build provenance before and after administrator approval. A temporary GitHub CLI verifier is downloaded for the check.
- Versions through 1.0.2 need one manual upgrade. Quit the interface from the tray, leave the VPN connected and reopen the manager after installation.

## Installation

Download the Debian package and SHA256SUMS to one directory. From that directory run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.0.3_all.deb
```

Open AdGuard VPN Manager from your application menu. Use the setup screen to install the CLI if needed and sign in through the browser.

## Scope and limitations

Use on a trusted single-user Ubuntu 24.04 or compatible Zorin desktop with an AppIndicator host. The account, tunnel and firewall are machine-wide. The guard starts at connection time. Boot, sign-in and intentional disconnects permit ordinary internet access. LAN access and automatic Tailscale exceptions are enabled by default. DNS can use local resolvers. The app verifies IPv4 connectivity over tun0. The automated tests do not establish continuous leak protection on every network.

See the [installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.3/README.md) and [security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.3/SECURITY.md) before use.
