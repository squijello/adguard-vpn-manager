• On smaller Wayland displays, Settings opens inside the existing window so the bottom controls stay within reach, even on the first launch.

• Select Settings again to return to the connection controls. Scroll within Settings if needed. Larger displays keep the expanded layout.

Your VPN settings and permissions stay unchanged.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.3_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.3/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.3/SECURITY.md)
