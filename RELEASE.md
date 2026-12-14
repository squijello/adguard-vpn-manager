• On Wayland, Settings now replaces the connection controls inside the existing window at every screen size. This also covers the X11 backend in a Wayland session.

• Select Settings again to return. Scroll within Settings if needed. Standalone X11 desktops keep the expanding layout.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.4_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.4/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.4/SECURITY.md)
