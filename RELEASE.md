• Review your General list under Settings → DNS and website exclusions → Website exclusions and select “Acknowledge these website exclusions” to opt in.

• A green split arrow in the window and tray means the kill switch is active and you approved the list. The listed sites still bypass the VPN and can see your real IP.

• Changing the General list resets approval. Selective mode and a disabled kill switch stay amber.

Changing only the acknowledgement requires administrator approval but does not reconnect the VPN. It applies to this computer and is off by default.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.3.0_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.3.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.3.0/SECURITY.md)
