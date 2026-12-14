• Select the gear in the title bar to open Settings. Use the back arrow or press Esc to return to your connection.

• Settings now stays within the same window on Wayland and X11. Scroll if you need more room for larger text.

• If you try to connect without a valid city, the app opens Settings and focuses the location field.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.2.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.2.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.2.0/SECURITY.md)
