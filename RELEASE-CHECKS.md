# Release checks

Record the build, OS, CLI version and result for each test. Mark anything untested explicitly. Use a local console and avoid sensitive traffic during network transitions.

## Laptop on Wi-Fi

1. Leave the old VPN connected. Install the manager and review the proposed city and old login service. Cancel once and verify the existing setup is unaffected.
2. On a user-owned CLI, cancel verification and confirm startup stays enabled. Retry verification, approve the protected copy and confirm root ownership, identical executable digest and unchanged login state. Then choose the city and approve disabling the old job. Verify the current tunnel stays up. If on standby, reboot, then open the manager manually. During this handoff ordinary internet is available.
3. Authenticate through the browser. Connect with the guard on. Check the server, public IP, tunnel route, LAN access, OpenCloud and Tailscale. Verify local services on the home network.
4. Switch between home Wi-Fi and a phone hotspot. Repeat with a temporary Wi-Fi outage and after suspend. Check live connectivity independently of the tray. Confirm the guard remains installed on tunnel loss. Use external observation for direct IPv4 and IPv6 leaks during these transitions. Record IPv6 as untested on IPv4-only networks.
5. Test disconnect, reconnect, tray close and reopen, opt-in login startup and passwordless permission enrollment and revocation. Reboot and confirm a single manager starts.
6. Keep the old installation until the replacement works. If reverting, turn off manager autostart, disconnect explicitly and quit the tray app before re-enabling the old login job.

## Kill switch exceptions

- Test Auto with Tailscale absent, stopped and running. Start, stop and restart it while the tray is open. Check the overlay with a remote peer after each refresh and confirm the guard stays active.
- With a local console test both LAN choices independently of Tailscale. Verify direct traffic to a LAN IP, local DNS and ordinary web access separately. Restore the desired settings. Confirm persistence after reconnect and login.

## Separate clean environment

- Test first launch without the CLI, installer approval and cancellation, fresh login, sign-out, supported update, reboot and removal. Verify no credential or configuration data was imported.
- Test an upgrade from Beta 2 with saved preferences, active guard and existing enrollment. Verify profile permissions, retained settings and CLI ownership. Test invalid paths, failed login and a second local account.
- Verify the documented firewall limits, recovery and behavior on Tailscale restart. Investigate any traffic outside the stated exceptions.

## Before publication

- Review source, dependencies, vendor verification, all Git history, artifacts and Actions logs for private data. Choose a license and enable private security reporting.
- Confirm project name and icon permissions before using vendor assets. Keep the unofficial disclosure.
- Review the exact release candidate, package checksum and installation instructions. Publish only with owner approval.

## Server switching and desktop status

- Upgrade while connected after quitting the previous tray. Check timing immediately and after 45 seconds. Compare the reported city with a fresh CLI response. Quit and reopen the tray. Check the name never carries over to a different tunnel.
- On trusted Wi-Fi check silent refresh at disconnected launch, after sign-in and after Disconnect. Confirm no extra authorization prompts, no refresh on auto-connect, and Retry only on failure without a saved list. Verify ascending numeric latency with unknown estimates last. Compare the list against native output. Search by ISO, country and multiword city. Save a choice and reopen. Test a failed refresh with a saved list.
- Test Fastest available and a fixed city separately. Confirm the service accepts both. Confirm the city reflects the actual connection and the update offer appears only while disconnected.
- While a city lookup is pending, disconnect and reconnect. Test a failed address probe and verify that online status is withheld. Check live controls, tunnel interruption, Wi-Fi roaming and resume again.

- Switch Toronto to Montreal over Wi-Fi. Check city confirmation, tunnel IP and firewall continuity. Repeat with Fastest available. Check that typing waits for Enter, selecting the current city does nothing and an offline selection stays disconnected.
- Test restart failure and verify direct internet stays blocked. With the kill switch initially disabled, verify temporary protection during switching and removal only after success.
- Confirm the progress spinner and status remain readable while switching in light and dark themes. Verify no previous IP or unconfirmed city is shown during the change. Check the expanded window height stays steady for Toronto to Montreal.

## 1.0 validation record

- [RC1 on Ubuntu 24.04](https://github.com/squijello/adguard-vpn-manager/actions/runs/49048635012) passed 99 unit tests, GTK light and dark scenarios, a Debian install/reinstall/removal cycle and network namespace tests including simulated tunnel loss and a failed server restart.
- A separate Ubuntu runner started with empty root-owned /opt and /usr/local directories in a private mount namespace. The manager detected the missing CLI, installed the vendor CLI 1.8.3 and reported login required. Desktop-user preflight and removal with the vendor CLI retained passed. No live account was used.
- Desktop and laptop beta testing included Zorin OS 18.2 on Wi-Fi, CLI 1.7.12 migration and update to 1.8.3, Toronto to Montreal switching, LAN and Tailscale combinations, passwordless startup and tray behavior.
- Outstanding manual coverage includes fresh account authentication on the final build, second-account behavior, independent dual-stack packet capture during live switching, roaming and suspend. The automated checks do not certify leak prevention.


## 1.1.0 testing

- Desktop release candidates with AdGuard VPN CLI 1.8.3 confirmed private DNS-over-HTTPS using the provider query log, a public lookup on tun0, and different IPv4 addresses for an excluded website and a control website while the guard reported active.
- RC5 passed 152 unit tests, desktop smoke checks in both themes, isolated network and split DNS tests, and signed-out CLI configuration readback. The reconnect failure test used a real firewall with simulated tunnel starts and profile writes.
- Selective routing, independent capture during live failure recovery, DNS restoration across suspend, and the complete [live checklist](TEST-1.1.md) remain unverified on the final build.
