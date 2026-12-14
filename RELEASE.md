# AdGuard VPN Manager 1.1.0

Open **Settings → DNS and website exclusions** to choose a resolver or change which websites use the VPN. Existing DNS settings stay in place until you change them.

- Choose System DNS, the VPN default, a preset or a custom server. Private AdGuard DNS users can paste their full device-specific DNS-over-HTTPS URL without credentials.
- General mode lets listed sites bypass the VPN. Selective mode sends only listed sites through it. Bypassed sites can see your regular IP even with the kill switch active. The blue split-arrow shield indicates General exclusions with the guard active. Selective mode shows amber.
- **Save and reconnect** applies changes while connected. Expect a brief interruption. AVM checks the guard, restarts the tunnel and attempts to restore the previous settings on failure. Check VPN status before browsing if recovery fails.
- Existing passwordless permissions are unchanged. Choose **Passwordless controls → Allow** again and restart the interface to allow programs in your active local account to view DNS and website lists. Saving still requires administrator approval. The first read may take about 30 seconds.

## Upgrade or install

In 1.0.6 or a 1.1.0 release candidate, choose **Settings → Check for updates** and approve the update. When upgrading from 1.0.5 or earlier with an active tunnel, check the kill switch and turn it on if needed to apply the current rules.

For a manual install, quit the tray interface first. Download the Debian package and SHA256SUMS into the same directory and run

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.1.0_all.deb
```

Open AdGuard VPN Manager from the application menu. The vendor CLI is installed separately through setup.

## Scope and limitations

Use a trusted single-user Ubuntu 24.04 or compatible Zorin desktop. The account, tunnel and firewall affect the entire machine. Boot, sign-in and intentional disconnects allow ordinary internet access. Local network access and automatic Tailscale exceptions are on by default. Local DNS can travel outside the VPN.

Live desktop testing covered private AdGuard DNS and General exclusions. Selective routing and failure recovery still need independent live verification. Tests cannot establish continuous leak protection on every network.

[Installation guide](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.0/README.md) · [Security notes](https://github.com/squijello/adguard-vpn-manager/blob/v1.1.0/SECURITY.md)
