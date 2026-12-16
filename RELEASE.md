DNS, website exclusions and post-quantum encryption now coordinate settings checks so identical commands cannot run at the same time. If a read times out or returns no usable output, the app can retry it once within the existing time limit.

Encryption checks run in the background so connection monitoring and Disconnect remain responsive. You can still edit DNS and website exclusions while connected.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.5_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.5/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.5/SECURITY.md)
