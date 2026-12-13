# AdGuard VPN Manager 1.0.5

- On startup or wake, AVM checks for updates if the last check was at least six hours ago. Continuously running desktops still check daily. You approve each installation.
- Run `avm status` or `avm status --json` to check the manager’s VPN connection without opening the window. The command uses the manager profile and asks AdGuard for the connected city when the cached result is missing or stale.

Versions 1.0.3 and 1.0.4 can install this update from the window or tray on their existing daily schedule. For manual upgrades, quit the interface first.

## Installation

Download the Debian package and SHA256SUMS to one directory. From that directory run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.0.5_all.deb
```

Open AdGuard VPN Manager from your application menu. Use the setup screen to install the CLI if needed and sign in through the browser.

## Scope and limitations

Use on a trusted single-user Ubuntu 24.04 or compatible Zorin desktop with an AppIndicator host. The account, tunnel and firewall are machine-wide. The guard starts at connection time. Boot, sign-in and intentional disconnects permit ordinary internet access. LAN access and automatic Tailscale exceptions are enabled by default. DNS can use local resolvers. The app verifies IPv4 connectivity over tun0. The automated tests do not establish continuous leak protection on every network.

See the [installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.5/README.md) and [security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.5/SECURITY.md) before use.

