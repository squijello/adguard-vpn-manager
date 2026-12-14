This maintenance update simplifies how Settings opens and closes. The layout stays the same as in v1.1.4.

• On Wayland, Settings uses the existing window. On standalone X11, the window expands to fit the controls.

• New automated checks verify that Settings starts at the top on both the first and second opening.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.5_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.5/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.5/SECURITY.md)
