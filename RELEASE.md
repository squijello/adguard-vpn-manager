If the kill switch is active and its firewall table disappears, VPN Manager now tries to restore it with your existing exceptions, even if you’ve quit the interface. There can be a gap before recovery. An existing table that can’t be verified is left in place.

Connect at login won’t clear an existing firewall. The switch now reflects verified protection during connection checks, and `avm status` distinguishes an unverified firewall from one that’s off. Disconnecting or turning the kill switch off still allows direct internet access.

## Installation

Choose Settings → Check for updates in AdGuard VPN Manager and approve the installation. Only the interface restarts.

For a manual upgrade, quit the interface from the tray first. Download the package and SHA256SUMS to the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.9_all.deb
```

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.9/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.4.9/SECURITY.md)
