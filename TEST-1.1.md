# AVM 1.1.0 RC5 live checks

Use a local session on a noncritical machine. Leave the laptop on stable until these pass. This is a test package. An intentional disconnect permits direct traffic. Pause private activity and background sync before any disconnect or bypass test. Keep the kill switch enabled for all connections. Do not share home addresses, private domains or account details.

## Baseline

1. Quit the old tray application, install RC5, reopen AVM. Confirm the existing location, local network and Tailscale choices. Inspect **Settings → DNS and website exclusions**. Choose Passwordless controls → Allow again to opt into background viewing, then restart the interface. Saving still requires administrator approval. Confirm that cancelling approval leaves the tunnel and settings unchanged. Record both lists and the original DNS setting locally.
2. Start with System DNS, General and no exclusions on a clean test profile. Do not clear an existing personal list. Connect and check the shield, tunnel, DNS link and a known fully qualified tailnet hostname. Repeat these checks at each step. Use a real known local name if you depend on one.

```sh
avm status --json
ip -4 route get 1.1.1.1
resolvectl --no-pager dns
resolvectl --no-pager domain
resolvectl --cache=no query example.org
```

3. Check the actual public resolver with a DNS leak test in a browser with its own secure DNS and proxy disabled for the test. Check IPv4 and IPv6 separately. A missing IPv6 connection is different from direct IPv6 access. Check the physical interface for unexpected plaintext queries with an independent capture. Resolver settings alone cannot prove the path.

## DNS

1. While connected, choose **AdGuard VPN default** and use **Save and reconnect**. Check that the guard stays on, the location preference persists and the tunnel comes back. Reopen to verify. Repeat the baseline. Public queries must no longer reach the LAN router outside the tunnel. The tailnet name must still resolve over Tailscale. Stop on an unexpected result.
2. Test one provider at a time, including a custom endpoint. Verify it independently using the provider's diagnostic page or a controlled resolver. Test a location switch, sleep and resume and reboot. Check DNS after each disconnect for restoration. The CLI controls DNS changes. Encrypted browser DNS may override system choices.
3. Reset to **System DNS**. Confirm the original resolver is back. Keep a record of the CLI version with the test results.

## Website routing

Use only consenting public test endpoints. These requests reveal your source IP to the two IP services. Compare locally. Record a disconnected baseline for both, then a connected baseline without exclusions. Use fresh connections with no HTTP proxy.

```sh
curl -q -4 --noproxy '*' -fsS --max-time 12 https://icanhazip.com
curl -q -4 --noproxy '*' -fsS --max-time 12 https://api.ipify.org
echo
```

1. General mode, add only icanhazip.com. Save and reconnect. The first endpoint should see the direct IP, the second should see the VPN IP. Confirm a blue split-arrow shield in the window and tray with the kill switch active. A blocked request or both endpoints using the same path is a failed or inconclusive check. Do not disable the firewall to make a test pass.
2. Remove the domain, save and reconnect. Both should use the VPN again. Test wildcard and apex entries separately with a controlled domain and subdomain. Check duplicate rejection, search, removal, cancel and clear confirmation.
3. Only on a disposable session, test Selective with api.ipify.org listed. This is also the manager's verification endpoint. Expect it to use the VPN while icanhazip.com uses direct internet. Test an unlisted control and confirm the warning. This mode may expose most traffic. Avoid sensitive work. Website rules control VPN routing and cannot override DNS filtering.
4. Restore General, the original lists and original DNS before returning to normal use or downgrading. Reconnect and verify again. Do not assume a package downgrade resets the separate CLI profile.

## Release gate

In an isolated VM, test dropped tunnels, failed DNS, loss of network, recovery, upgrades, removal and idle reconnects while capturing outbound traffic. Verify no unexpected direct access, DNS fallback or persistence of test exclusions. Repeat on the target desktop. A CLI setting readback or a synthetic namespace test cannot establish authenticated routing.
