# AdGuard VPN Manager 1.0.1

An unofficial Linux desktop controller for the separately installed AdGuard VPN CLI. The application is independent of AdGuard and uses original artwork.

- Keep the last confirmed city if a background refresh times out. Switching tunnels clears the previous confirmation.
- Check GitHub daily for stable manager updates. The window and tray menu link to the release when one is available. No automatic installation or administrator prompt. When disconnected the check uses your ordinary connection.
- Upgrading from 1.0.0 is manual. Choose **Quit interface** in the tray, leave the VPN connected, install the package below and reopen the app. Keep the existing installation and settings in place.

## Installation

Download both attached files to one directory. From that directory run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.0.1_all.deb
```

Open AdGuard VPN Manager from your application menu. Use the setup screen to install the CLI if needed and sign in through the browser.

## Scope and limitations

Use on a trusted single-user Ubuntu 24.04 or compatible Zorin desktop with an AppIndicator host. The account, tunnel and firewall are machine-wide. The guard starts at connection time. Boot, sign-in and intentional disconnects permit ordinary internet access. LAN access and automatic Tailscale exceptions are enabled by default. DNS can use local resolvers. The app verifies IPv4 connectivity over tun0. The automated tests do not establish continuous leak protection on every network.

See the [installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.1/README.md) and [security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.1/SECURITY.md) before use.
