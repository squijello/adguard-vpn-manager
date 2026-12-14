• On X11, opening Settings now moves the window up just enough to clear the taskbar, including the first time after launch.

• On smaller screens, scroll within Settings to reach the remaining controls. On Wayland, the desktop manages window placement and the app allows room for scrolling.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.2_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.2/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.2/SECURITY.md)
