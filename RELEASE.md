• Update dialogs show complete release highlights with a link to the full notes. The Update and Cancel buttons stay visible as you scroll.

• DNS help follows your provider selection. Website lists show when they are empty or when a search has no matches.

• Clearer prompts explain passwordless permissions, site exclusions and actions that need approval.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.1_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.1/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.1/SECURITY.md)
