# AdGuard VPN Manager for Linux

A GTK desktop app for the AdGuard VPN command-line client. Search for a city, choose the fastest available server, switch locations, or connect automatically when you sign in to your desktop. The system tray shows the current protection state.

**Independent community project.** This application uses its own artwork. It is unaffiliated with AdGuard and has no endorsement from AdGuard. The vendor CLI is installed separately and is subject to its own terms.

## Install 1.4.6

Designed for Ubuntu 24.04 and compatible Zorin OS desktops with systemd, cgroup v2, nftables and an AppIndicator host. The CLI must support your architecture. The desktop tests used Zorin OS 18.2 on x86-64. Tailscale and a home network are optional.

**Before installing**, review [network policy](#network-policy) and [security notes](SECURITY.md). The tunnel, VPN account and firewall affect the entire machine. Use a trusted single-user computer. The kill switch does not protect boot, login before connection, or intentional disconnects. Local network access is enabled by default and local DNS may travel outside the VPN.

Download the [Debian package](https://github.com/squijello/adguard-vpn-manager/releases/download/v1.4.6/adguard-vpn-manager_1.4.6_all.deb) and [SHA256SUMS](https://github.com/squijello/adguard-vpn-manager/releases/download/v1.4.6/SHA256SUMS) to the same directory. For upgrades, choose **Quit interface** from the tray first. Run these commands in the download directory.

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.4.6_all.deb
```

The checksum checks file integrity. Download both files from the project release. Open **AdGuard VPN Manager** from the application menu or run `avm` as your desktop user.

## Check the manager connection

Run `avm status` in a terminal, or `avm status --json` for the backend fields. Both use the same authorization as the tray and can prompt for administrator approval. Neither opens the desktop window. The personal `adguardvpn-cli status` command and its default root profile use separate data directories.

The connected city comes from AdGuard. A requested location alone stays unconfirmed. The tunnel IPv4 check verifies connectivity independently and does not geolocate your IP. In scripts, check for `"mode": "online"` in the JSON. A successful status query can report an offline VPN.

## Build from source

Use a recent GitHub CLI with `gh attestation trusted-root` support and network access to obtain the verification roots during packaging.

```bash
python3 -m unittest -v
bash build.sh
(cd dist && sha256sum -c SHA256SUMS)
```

## First launch

1. Open **AdGuard VPN Manager**. Choose Fastest available or a supported city. Check any suggestion taken from an old connection script. You can change the city later under Settings.
2. Authorize monitoring. The manager reuses a trusted CLI at `/usr/local/bin/adguardvpn-cli`. If it is absent, **Install** requests administrator approval. See [security notes](SECURITY.md) before installing.
3. Select **Sign in** when prompted and complete the browser flow. The manager uses a machine-wide account. The personal CLI profile stays separate. No credentials are copied.
4. Choose **Connect**. Confirm the city, tunnel and kill switch. Direct internet is available during setup. Enabling **Connect at login** is optional. Automatic startup can prompt unless you enable the optional permission below.

### Open Settings

The app checks post-quantum encryption in the background. If AdGuard times out or fails to return settings, the app retries the affected read once within the original time limit.

Hover over a control or its setting label for help. Disabled controls explain when they become available.

Select the gear in the upper-left corner of the title bar. Settings opens in the same window on Wayland and X11. Use the back arrow or press **Esc** to return to the connection controls. If the controls need more room, scroll within Settings.

**Post-quantum encryption** reads the AdGuard CLI preference. Changing it requires administrator approval. When connected, confirm a brief interruption to reconnect with the kill switch in place. If the new tunnel cannot be verified, the manager attempts to restore the previous setting and connection and retains the kill switch. Check the connection before browsing after an error.

**Account details** is available while signed in and disconnected with the firewall guard inactive. It reads live subscription details when opened. The manager never disconnects for a lookup. Viewing requires administrator approval unless you grant passwordless viewing. Unavailable fields show a dash. Reveal shows the email until you hide it or leave this view. Manage account opens AdGuard in your browser. Disconnect before signing out. Signing out affects everyone using the manager profile.

### Moving from a previous installation

If setup offers **Verify and secure CLI**, leave the old VPN running. The desktop fetches AdGuard’s signing key and checks the signature. Approve the protected copy only if you want to replace the shared CLI installation. Version 1.0 supports automatic repair for one reviewed Linux 1.7.12 build. Other user-writable builds require review. A failed check or cancelled authorization leaves the old login service enabled. After success, review the old login checkbox and click Continue separately. See SECURITY.md for the backup and shell completion behavior.

- Manager upgrades keep saved city and guard preferences, autostart, enrollment and the manager profile. If an older manager has an autostart entry but no preferences file, its original Toronto default is retained.
- First-run setup recognizes the per-user `adguard-vpn-login.service` file. Check the box and continue to disable that login job. Quit from the tray to leave it enabled. The manager never runs or deletes your old scripts. It leaves sudo rules and old account data alone. Review those separately after migration.
- If the old firewall is still active, restart after saving setup. Open the app again from Applications. **The old tunnel ends at restart and ordinary internet is available until the new connection starts.** For another active VPN, disconnect it using its own controls. An unmanaged tun0 or legacy firewall keeps this manager on standby.
- The CLI binary is shared. Only update while intentionally disconnected. Reconnect manually afterward.

## Optional passwordless controls

In Settings open Passwordless controls and choose Allow or Revoke. Authenticate the change and restart the interface. On a local console the equivalent commands are:

    sudo /usr/lib/avm/access allow
    sudo /usr/lib/avm/access revoke

Choose one command. This permission persists across upgrades. Grants made before 1.4.2 do not include account viewing. Choose Allow again to add it. AVM requests the DNS profile only when you open its editor. Quit and reopen after changing permission. Any program in the enrolled active local account can read the full account email and subscription, view DNS settings and private website lists, check status, start or stop the machine-wide VPN and turn off the firewall guard. Only enroll a trusted account. The rule checks the polkit subject and exact control executable. Other accounts and inactive or remote sessions retain normal authorization. Signing in and out, enrollment, CLI installation and updates use separate privileged paths. Revoke before deleting or renaming the user. Already running monitors must exit to end their existing authorization. Package removal deletes the generated rules.

## DNS and website exclusions

Open **Settings → DNS and website exclusions**. While connected to a managed tunnel, the editor displays the last saved profile when available and labels it as saved. This works across interface restarts. It does not confirm the current live configuration. When disconnected or without a saved profile the editor queries AdGuard directly. A live read can still time out while connected. In that case, try again after a deliberate disconnect when direct internet access is appropriate.

Saving requires administrator approval and a live check. If the CLI cannot verify the original values, the manager stops before applying your edits. When connected, Save and reconnect restarts the tunnel using the saved location choice, with the guard in place. The fastest location can change. Expect an interruption. If recovery fails, check VPN and firewall status before browsing. An intentional disconnect opens direct internet access. Changes affect the machine. Read [the live test checklist](TEST-1.1.md) before enabling either feature.

System DNS leaves the system resolver in place. Other choices delegate DNS changes to AdGuard while connected. The displayed selection records configuration. Check the actual resolver, local names and Tailscale separately. Custom DNS accepts an IP, tls://hostname or https://hostname/dns-query without credentials. Private AdGuard DNS users can paste the full https://d.adguard-dns.com/dns-query/DEVICE_ID URL. Treat this URL as private. It is visible to enrolled viewers and may appear in the local CLI process arguments during a change.

General lets listed sites bypass the VPN. Selective sends only listed sites through it and may expose most traffic. These are separate lists of up to 200 domains each. Use separate entries for example.org and *.example.org. Website routing does not change DNS filtering. AVM leaves its firewall rules intact. The VPN service itself has direct network access. With the kill switch active, a blue split arrow indicates unacknowledged General exclusions. Selective mode and an inactive kill switch both show an amber warning. An observed IP only describes the verification request.

### Acknowledge website exclusions

Under **Settings → DNS and website exclusions → Website exclusions**, choose General, clear any search, review the full list and select **Acknowledge these website exclusions**. Choose **Save** and approve the administrator prompt. To undo, clear the checkbox and save again. Changing just the acknowledgement does not reconnect the VPN. Editing DNS or website rules while connected still requires **Save and reconnect**.

The checkbox is off by default. With a managed connection and the kill switch active, the window and tray show a green split arrow for the acknowledged list. **Site bypass active** remains visible because those sites can still see your real IP. Selective mode and an inactive or unverified kill switch stay amber.

The choice applies to this computer and survives restarts and upgrades. The manager compares a root-private fingerprint with the saved General list. Only the acknowledgement flag is added to status. Saving a changed General list or switching to Selective clears the previous approval. You can acknowledge the new list when saving it. DNS-only changes preserve the choice. The indicator reflects the saved profile and cannot verify the route of an individual website request.

## Network policy

The guard is enabled by default on connection. It installs an output drop policy before starting the tunnel and preserves it after a failed attempt once installed. A failure to install the policy cannot provide protection. The guard does not cover boot, initial authentication, intentional disconnect, or installation. Login startup is opt-in. The interface starts in the tray on login and opens if setup, sign-in or connection recovery needs attention. Close the window with X to keep the tray and status monitor running. Launch AdGuard VPN Manager from Applications or choose Open AdGuard VPN Manager in the tray to show the same window again. Quit interface stops the GUI and monitor without requesting a VPN disconnect. The status monitor and connection request can each prompt for administrator authorization. Existing passwordless rules for vpn-on do not authorize the new helper. Never grant blanket passwordless access to the helper or pkexec.

### Kill switch exceptions

Settings apply to the machine-wide output filter. With a protected connection, changing either setting replaces the filter in one nftables transaction. Otherwise the choices are saved for the next guarded connection. They do not change routing when the guard is disabled. After upgrading from an older build, reconnect once to activate the new policy.

- **Allow local network** defaults to on. Allows private IPv4, unique-local IPv6, link-local and multicast destinations. Turning it off removes those direct exceptions. Local DNS, printers, discovery and direct access to home servers can stop working. This is an outbound filter. It does not block incoming connections or isolate devices reachable through the tunnel or tailnet.
- **Tailscale** defaults to Auto. A running tailscaled service with an identifiable systemd cgroup receives an exception for its daemon and tailscale0. An absent or stopped service does not delay login or get started by the manager. The tray monitor checks the cgroup on each poll (normally every eight seconds). It refreshes the Tailscale chain atomically on changes. Keep the tray running for this behavior. After quitting the interface the installed rules remain until reopened or reconnected.
- **Off** removes both Tailscale exceptions and blocks direct output on tailscale0. It does not stop the daemon or prevent it from using otherwise allowed routes. Local network access and Tailscale are independent.

The dedicated avm.slice permits direct traffic from the VPN service without reading historical endpoints. Other exceptions are loopback, tun0, DHCP and IPv6 neighbor discovery. The manager assumes exclusive use of tun0. The manager enforces TUN, automatic routing, unchanged system DNS by default, crash reports off and the release channel before connecting. Before starting the tunnel it also disables anonymized usage reporting. The configuration checks were designed around CLI 1.7.12. Earlier desktop builds also connected with CLI 1.8.3. Missing fields or a failed settings readback stop the connection. This check does not cover initial installation or sign-in. It does not import the legacy profile. Automatic connection waits up to 30 seconds for a default IPv4 route. A timeout skips startup without installing a guard. Connection validation uses api.ipify.org over tun0. No personal hostnames or IP addresses are needed.

## Local recovery and removal

If connection fails, wait for status to refresh. Disconnect explicitly to restore ordinary internet access. From a local console the equivalent command is

    sudo /usr/lib/avm/backend off

Other helper commands are status and on Toronto on. If the service cannot stop cleanly, inspect systemctl status avm-tunnel.service and sudo nft list table inet avm_guard. Removing the guard permits direct Internet access.

Turn off Connect at login, disconnect, sign out and quit the tray application before removal.

    sudo apt remove adguard-vpn-manager

Removal keeps the shared vendor CLI, profile and preferences. A user autostart file at ~/.config/autostart/avm.desktop stays if enabled.

## Validation and releases

Push and pull request builds run unit tests, package the app, install it, exercise simulated UI states under Xvfb and remove it. Release builds publish the tested package and SHA-256 file together. No live credentials belong in CI.

Before deployment verify browser login, observed city and public IP, IPv4 and IPv6 routing, local and tailnet DNS and access, tray reopen, intentional disconnect, connection failure, unexpected tunnel loss, reboot and removal in a VM. Check for direct traffic from outside the tunnel using an independent network capture. Mock tests alone cannot establish these properties.

## Monitoring a connected tunnel

The tray checks the service, process, interface, IPv4 route and guard on each poll. It checks the public IPv4 address via api.ipify.org bound to tun0 in a background worker, initially and roughly every 30 seconds. Checking connection means internet access has not yet been verified. A fresh terminal status command still probes tun0 and can take up to the network timeout. These checks sample connectivity and cannot rule out transient leaks.

The CLI can take 27 seconds to report a city. Tracing showed attempts to bind to the physical Wi-Fi interface before it contacted the local VPN socket. The manager grants no new network exception. A single background CLI lookup gets up to 45 seconds. Confirmed cities are shared under /run/avm for the same interface index, PID and process start time. Refresh starts after four minutes. A slow or failed refresh keeps the last confirmed city for that tunnel. A replacement tunnel requires a new confirmation. Until then, the window and tray can display the explicit destination from the running tunnel process. Hover over the connection details to see when confirmation is pending. The status helper keeps requested_location separate from the confirmed city. Standalone status refreshes a missing or stale city, allowing up to 45 seconds for AdGuard before the normal connectivity checks. If the tray is already looking up the city, status shares its result. A city lookup never holds the VPN command lock.

Starting with 1.0.6, open **Settings → Check for updates** to query GitHub immediately. The button checks the manager, leaves installation up to you and shows a retry message if the request fails. The last known offer survives a failed check.

When upgrading from 1.0.5 or earlier with the VPN connected, the old firewall remains in place. AVM reports its kill switch as off until the new rules can be verified. With the tunnel online, turn the kill switch on in AVM to apply and verify the new policy. Check `avm status` before relying on it.

At startup and after the computer wakes from sleep, the app checks GitHub for a stable release if at least six hours have passed since its last attempt. Time asleep or powered off counts. During uninterrupted use it checks daily. The app waits for a verified connection or an ordinary disconnected state before checking. When disconnected, GitHub can see your regular public IP. No account, location or settings are sent. The check time and version are cached under avm/release.json in the desktop cache. Versions through 1.0.2 need one manual upgrade to 1.4.6. Later updates appear in the window and tray. Click the notice to review the release notes, select Update and approve installation through the system prompt. The desktop downloads the package, signed provenance and a temporary checksum-pinned GitHub CLI verifier. No GitHub account is needed. The interface restarts after success. The tunnel service stays running during a normal upgrade. If verification fails, the installer stops. See [security notes](SECURITY.md).

CLI update offers come from disconnected CLI status and are shown only while disconnected. The idle monitor caches a disconnected result for up to two minutes. An explicit status request or an account or connection change triggers fresh checks.

## Choosing a location

Use the arrow beside the location in setup or Settings. Select Fastest available to let AdGuard choose on each connection, or type a city. Under **VPN location**, choosing a different destination while connected switches immediately. Press Enter to apply a typed city. While disconnected, the selection is saved without connecting. The switch keeps the active kill switch in place. If disabled, it temporarily enables protection until the new session and tunnel IP are verified. A failed restart leaves protection on. An explicit Disconnect allows ordinary internet access. A saved list can be searched by city, country or ISO code. Ping estimates reflect the last refresh.

The picker shows Fastest available first, followed by cities in ascending order of estimated latency. Ties sort by city and missing estimates appear last. The selection stays unchanged.

The list refreshes in the background on ordinary startup while signed in and disconnected, after sign-in and after an intentional disconnect. Automatic connection at login skips the startup refresh. The CLI contacts AdGuard using ordinary internet access. Never turn off protection solely to populate the list on an untrusted network. The list is saved under the desktop cache directory in avm/locations.json and remains available during protected sessions. A failed refresh preserves the previous list. If no list is available, open the picker while disconnected to retry. The first setup can proceed before a catalog is available.

## Desktop indicators

Green indicates a managed tunnel with an output drop policy. Amber calls for attention, including a connected tunnel with the switch off. Gray indicates no confirmed connection. The drop policy check cannot detect every possible extra accept rule. When disconnected the switch sets the next connection preference. While connected it reflects the live policy. The interface follows the desktop GTK theme. Settings and Account details scroll within the connection window. Manual resizing is disabled.

The application, desktop launcher and icon share the ID io.github.squijello.VpnManager. A pinned shortcut to avm.desktop may need to be replaced. The user login file remains at ~/.config/autostart/avm.desktop so existing startup preferences continue working. The window and tray share the shield artwork. A teal keyhole indicates a protected connection, an amber exclamation mark signals attention and a grey dash indicates no confirmed connection. During a server switch the tray shows a grey shield with three dots. All artwork is original. For Fastest available, or when the active process has no readable explicit destination, the city appears only after AdGuard confirms it.

See [release checks](RELEASE-CHECKS.md) for test coverage and remaining limits.

## Licence

The manager and original artwork are distributed under [`GPL-3.0-only`](LICENSE). See [COPYRIGHT](COPYRIGHT). The separately installed AdGuard VPN CLI and vendor trademarks are excluded.
