# AdGuard VPN Manager 1.0.6

- AVM verifies the full kill-switch ruleset and narrows DHCP and IPv6 discovery exceptions.
- Settings now includes Check for updates and a clearer version label. First-run setup lets you disable local access before connecting and explains local DNS exposure.
- The interface recovers after a five-minute installer timeout.

Upgrading from 1.0.5 or earlier with the VPN connected? If the kill switch shows as off, turn it on to apply and verify the new rules. You can stay connected. RC1 users can upgrade through Settings.

## Installation

Download the Debian package and SHA256SUMS to one directory. From that directory run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.0.6_all.deb
```

Open AdGuard VPN Manager from your application menu. Use the setup screen to install the CLI if needed and sign in through the browser.

## Scope and limitations

Use on a trusted single-user Ubuntu 24.04 or compatible Zorin desktop with an AppIndicator host. The account, tunnel and firewall are machine-wide. The guard starts at connection time. Boot, sign-in and intentional disconnects permit ordinary internet access. LAN access and automatic Tailscale exceptions are enabled by default. DNS can use local resolvers. The app verifies IPv4 connectivity over tun0. The automated tests do not establish continuous leak protection on every network.

See the [installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.6/README.md) and [security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.0.6/SECURITY.md) before use.

