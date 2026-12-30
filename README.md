# AdGuard VPN Manager for Linux

I put this together because I thought it would be nice to have a straightforward way to use the [AdGuard VPN CLI](https://github.com/AdguardTeam/AdGuardVPNCLI) on Linux. You should be able to glance at the tray and know whether you’re connected, whether the kill switch is active and whether you’ve configured any websites to bypass it.

The manager is a GTK desktop app. AdGuard’s CLI still handles the VPN connection.

[Install](#installation) · [First launch](#first-launch) · [Locations](#choosing-a-location) · [DNS and website exclusions](#dns-and-website-exclusions) · [Updates](#updates) · [Troubleshooting](#local-recovery-and-removal)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/connected.png">
    <img src="docs/screenshots/light/connected.png" alt="Connected to Toronto with the kill switch active and an example tunnel IP" width="340">
  </picture>
  &nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/settings.png">
    <img src="docs/screenshots/light/settings.png" alt="Settings with Toronto selected, post-quantum encryption on, local access allowed and Tailscale set to Auto" width="340">
  </picture>
</p>

The rings around the shield follow its colour. You can also read the connection and kill switch status directly below it. If websites bypass the VPN, that stays visible even after you acknowledge the exceptions.

*All screenshots use simulated states and sample data, including the locations, IP address, account details, DNS server and website lists. The app follows your desktop’s GTK theme. You can see the [light](docs/screenshots/light) and [dark](docs/screenshots/dark) versions here.*

**Independent community project.** I’m not affiliated with AdGuard, and AdGuard hasn’t endorsed this project. The manager uses its own artwork. The separately installed CLI is subject to AdGuard’s terms.

<a name="installation"></a>

## Install 1.7.5

Designed for Ubuntu 24.04 and compatible Zorin OS desktops with systemd, cgroup v2, nftables and an AppIndicator host. The CLI must support your architecture. Tailscale and local network access are optional.

**Before installing**, review [network policy](#network-policy) and [security notes](SECURITY.md). The tunnel, VPN account and firewall affect the entire machine. Use a trusted single-user computer. The kill switch does not protect boot, login before connection, or intentional disconnects. Local network access is enabled by default and local DNS may travel outside the VPN.

Download the [Debian package](https://github.com/squijello/adguard-vpn-manager/releases/download/v1.7.5/adguard-vpn-manager_1.7.5_all.deb) and [SHA256SUMS](https://github.com/squijello/adguard-vpn-manager/releases/download/v1.7.5/SHA256SUMS) to the same directory. For upgrades, choose **Quit Interface** from the tray first. Run these commands in the download directory.

```bash
sha256sum -c SHA256SUMS && sudo apt install ./adguard-vpn-manager_1.7.5_all.deb
```

The checksum lets you verify the downloaded package. Download both files from the project release. Open **AdGuard VPN Manager** from the application menu or run `avm` as your desktop user.

## First launch

If you’d prefer to let AdGuard choose each time you connect, leave **Fastest available** selected. You can change your mind at any point in Settings.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/setup.png">
    <img src="docs/screenshots/light/setup.png" alt="First launch with Fastest available selected and local network access enabled" width="340">
  </picture>
  &nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/disconnected.png">
    <img src="docs/screenshots/light/disconnected.png" alt="Disconnected with the kill switch enabled for the next connection" width="340">
  </picture>
</p>

1. Open **AdGuard VPN Manager**. Check the suggested location, particularly if you previously used a connection script. Leave **Allow local network access** enabled if you need to reach devices on your home network.
2. Select **Continue** and authorize monitoring. The manager can use a trusted CLI at `/usr/local/bin/adguardvpn-cli`. If it’s missing, select **Install** and approve the installation.
3. Select **Sign in** and complete the process in your browser. The manager uses a separate, machine-wide profile. It won’t copy the credentials from your personal CLI profile.
4. Select **Connect** and check the city and kill switch status. **Connect at login** is optional. You may be prompted for authorization at login unless you enable [passwordless controls](#optional-passwordless-controls).

If another program removes the manager’s nftables table, a separate filter still checks which interface and service each outgoing connection uses. The manager listens for firewall changes and checks every second as a fallback. Recovery works even after you quit the interface. An existing table with unexpected rules is left in place for review. Connect at login won’t remove it.

One distinction worth making here is that the kill switch can be toggled on while you’re disconnected. That’s your preference for the **next** connection. You still have direct internet access during setup and after deliberately disconnecting.

### Moving from a previous installation

<details>
<summary>Existing CLI installations, login scripts and older firewall rules</summary>

If setup offers **Verify and secure CLI**, leave the old VPN running. The desktop fetches AdGuard’s signing key and checks the signature. Approve the protected copy only if you want to replace the shared CLI installation. The manager supports automatic repair for one reviewed Linux 1.7.12 build. Other user-writable builds require review. A failed check or cancelled authorization leaves the old login service enabled. After success, review the old login checkbox and click Continue separately. See SECURITY.md for the backup and shell completion behavior.

- Manager upgrades keep saved city and guard preferences, autostart, enrollment and the manager profile. If an older manager has an autostart entry but no preferences file, its original default city is retained.
- First-run setup recognizes the per-user `adguard-vpn-login.service` file. Check the box and continue to disable that login job. Quit from the tray to leave it enabled. The manager never runs or deletes your old scripts. It leaves sudo rules and old account data alone. Review those separately after migration.
- If the old firewall is still active, restart after saving setup. Open the app again from Applications. **The old tunnel ends at restart and ordinary internet is available until the new connection starts.** For another active VPN, disconnect it using its own controls. An unmanaged tun0 or legacy firewall keeps this manager on standby.
- The CLI binary is shared. Only update while intentionally disconnected. Reconnect manually afterward.

</details>

### Open Settings

Select the gear in the upper left. The window is sized to fit Settings when you open the app. On smaller displays, you can scroll through the options without the scrollbar covering the controls. Use the back arrow or **Esc** to return.

Hover over a label or control for an explanation, including why an option might be unavailable.

**Post-quantum encryption** reflects the preference reported by AdGuard. The manager checks it in the background. Changing it requires administrator approval. If you’re connected, you’ll be asked to confirm a brief reconnect with the kill switch in place. If verification fails, the manager attempts to restore the previous setting and connection and retains the kill switch. Check the status before browsing after an error.

## Choosing a location

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/locations.png">
    <img src="docs/screenshots/light/locations.png" alt="Location picker with search, Fastest available and cities sorted by estimated ping" width="350">
  </picture>
</p>

Select the arrow beside **VPN location** and search by city, country or country code. You can also type a city directly into the location field and press **Enter**.

Click the star beside a city to keep it just below **Fastest available**. Click it again to remove it from your favourites. Neither action changes your connection.

If you’re disconnected, the manager remembers your choice. **If you’re connected, choosing another city switches immediately.** The kill switch stays in place during the switch. If you normally leave it off, the manager enables it temporarily until it verifies the new session and tunnel IP. A failed restart leaves it on.

<details>
<summary>How the location list and ping times are updated</summary>

Favourites and the remaining locations are each sorted by estimated latency. Ties sort by city and missing estimates appear last. Favourites are saved locally with your preferences.

The list refreshes in the background on ordinary startup while signed in and disconnected, after sign-in and after an intentional disconnect. Automatic connection at login skips the startup refresh. The CLI contacts AdGuard using ordinary internet access. Never turn off protection solely to populate the list on an untrusted network. The list is saved under the desktop cache directory in avm/locations.json and remains available during protected sessions. A failed refresh preserves the previous list. If no list is available, open the picker while disconnected to retry. The first setup can proceed before a catalog is available.

</details>

## DNS and website exclusions

Changing your DNS provider and choosing which sites use the VPN are two separate decisions. You’ll find these options under **Settings → DNS and website exclusions**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/dns.png">
    <img src="docs/screenshots/light/dns.png" alt="Custom DNS with a sample DNS over HTTPS address" width="460">
  </picture>
</p>

You can keep **System DNS**, select a preset or enter a custom server. If you use a personal AdGuard DNS server, enter the full device URL, including the identifier at the end. The example in the screenshot is fictional.

**While connected**, the editor opens the last saved profile if one exists and labels it as saved. That way, you can review your settings even if the CLI is taking a while to respond. When disconnected, or if you’ve never saved a profile, the editor needs a live response. A failed read gets one retry within its execution time limit. If it still times out, try again when you’re comfortable disconnecting.

Saving requires administrator approval. The manager checks the live values first and stops if it can’t verify them. **Save and reconnect** briefly interrupts the connection and keeps the kill switch in place. If you chose Fastest available, you may reconnect to a different city. If recovery fails, check the VPN and firewall before browsing.

<details>
<summary>Supported DNS formats and privacy considerations</summary>

System DNS leaves the system resolver in place. Other choices delegate DNS changes to AdGuard while connected. The displayed selection records configuration. Check the actual resolver, local names and Tailscale separately. Custom DNS accepts an IP, tls://hostname or https://hostname/dns-query without credentials. Private AdGuard DNS users can paste the full https://d.adguard-dns.com/dns-query/DEVICE_ID URL. Treat this URL as private. It is visible to enrolled viewers and may appear in the local CLI process arguments during a change.

Changes affect the whole computer. See the [live test checklist](TEST-1.1.md) for DNS and website routing checks.

</details>

### Which websites use the VPN?

The two modes work in opposite directions. If you only want a couple of websites to bypass the VPN, **General** is the one you want.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/general.png">
    <img src="docs/screenshots/light/general.png" alt="General mode with two example exclusions and the acknowledgement checkbox" width="360">
  </picture>
  &nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/selective.png">
    <img src="docs/screenshots/light/selective.png" alt="Selective mode with only example.net using the VPN" width="360">
  </picture>
</p>

- **General** lets the websites you list bypass the VPN. Other sites use the VPN.
- **Selective** sends only the websites you list through the VPN. Everything else can use your regular connection, even with the kill switch on.

Each mode keeps its own list of up to 200 domains. Add `example.org` and `*.example.org` separately if you want to include both the domain and its subdomains. Bypassing the VPN doesn’t turn off DNS filtering.

### Acknowledge website exclusions

If you’ve deliberately excluded a website, you probably don’t need a reminder to review it every time you look at the tray. I still wanted it to be obvious that some traffic was bypassing the VPN.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/bypass.png">
    <img src="docs/screenshots/light/bypass.png" alt="Site bypass active with a blue split arrow before acknowledgement" width="340">
  </picture>
  &nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/acknowledged.png">
    <img src="docs/screenshots/light/acknowledged.png" alt="Site bypass active with a green split arrow after acknowledgement" width="340">
  </picture>
</p>

With the kill switch active, the split arrow changes from blue to green once you acknowledge the list. **Site bypass active** stays visible. Those sites can still see your regular IP address.

To acknowledge the list, choose **General**, clear the search field, review every entry and select **Acknowledge these website exclusions**. Choose **Save** and approve the prompt. Changing just the acknowledgement won’t reconnect the VPN. Clear the checkbox and save to undo it.

The preference applies to this computer. Changing the General list or switching to Selective clears it. A DNS-only change preserves it. The manager compares a root-private fingerprint of the saved list and reports only the acknowledgement flag in status. The indicator can’t verify the route of an individual request.

## Connection details

Open **Settings → Connection details** to check the connection, kill switch, session duration and data transferred through the tunnel. You can leave this page open while you use the VPN. The main window stays the same size.

Duration is measured from the start of the tunnel process, including sleep. The transfer totals come from the current tunnel interface. They’re estimates for that interface, not your subscription usage. Reopening the app doesn’t reset them. When a new tunnel interface is created, it has its own counters. A dash means the figures aren’t available.

If you’re troubleshooting, click **Export diagnostics**. You’ll see the entire report before choosing where to save it. It includes the manager version, connection and kill switch status, whether the tunnel IPv4 check succeeded and whether counters are available. Nothing is uploaded. Review the report before sharing it.

## Account details

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/account.png">
    <img src="docs/screenshots/light/account.png" alt="Account details showing a masked email and sample Premium subscription" width="350">
  </picture>
</p>

I’ve kept the email address hidden by default. Select **Reveal** to see it. Leaving the page hides it again. **Manage account** opens AdGuard in your browser.

Account details and sign-out are available when you’re signed in, disconnected and the kill switch is inactive. The CLI can have trouble retrieving subscription details while connected, and the manager won’t disconnect you to look them up. It requests live details when you open the page and shows a dash for unavailable fields. Viewing requires approval unless you’ve granted passwordless access. Signing out affects everyone using the shared profile.

## Optional passwordless controls

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/permissions.png">
    <img src="docs/screenshots/light/permissions.png" alt="Passwordless controls showing permissions and the Revoke and Allow buttons" width="460">
  </picture>
</p>

If you use **Connect at login**, you may prefer to have the VPN start without being asked for a password. I’d only enable this on a computer and account you trust.

**Any application in your active local session** can then start or stop the VPN, disable the kill switch, check status and read your DNS settings, website lists, full account email and subscription details. Saving settings, changing permissions, signing in or out and installing updates still require separate approval.

Choose **Settings → Passwordless controls → Allow** or **Revoke**. Approve the change, select **Quit Interface** from the tray and reopen the manager. Existing monitors retain their authorization until they exit.

<details>
<summary>Terminal commands and existing permissions</summary>

Run one of these commands from a local console.

    sudo /usr/lib/avm/access allow
    sudo /usr/lib/avm/access revoke

Access persists across upgrades. If you enabled it before 1.4.2, choose **Allow** again to include account viewing. The rule checks the polkit subject and the exact control executable. Other accounts and inactive or remote sessions retain normal authorization. Revoke access before deleting or renaming the user. Package removal deletes the generated rules.

</details>

## Desktop indicators

Close the window to keep the manager running in the tray. When you reopen it, you’ll see the connection screen. Minimize the window if you want to come back to the page you’re on.

**Quit Interface** stops the monitor and leaves the VPN alone. **Disconnect** ends the VPN connection and allows direct internet access.

| Shield | What it means |
| --- | --- |
| <img src="icons/avm.svg" width="28" alt="Teal keyhole"> | Connected with the kill switch active. |
| <img src="icons/avm-offline.svg" width="28" alt="Grey dash"> | No confirmed VPN connection. |
| <img src="icons/avm-switching.svg" width="28" alt="Three dots"> | Switching locations. |
| <img src="icons/avm-bypass.svg" width="28" alt="Blue split arrow"> | General exclusions are active and haven’t been acknowledged. |
| <img src="icons/avm-acknowledged.svg" width="28" alt="Green split arrow"> | You’ve acknowledged the current General exclusions. The bypass is still active. |
| <img src="icons/avm-alert.svg" width="28" alt="Amber exclamation mark"> | Check the status before browsing. Selective mode and a connection without the kill switch both use this icon. |

<details>
<summary>Why the shield can be amber while connected</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/unguarded.png">
    <img src="docs/screenshots/light/unguarded.png" alt="Connected with the kill switch turned off and an amber shield" width="340">
  </picture>
  &nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/selective-status.png">
    <img src="docs/screenshots/light/selective-status.png" alt="Selective VPN with the kill switch active and an amber shield" width="340">
  </picture>
</p>

In the first example, the VPN is connected but the kill switch is off. In the second, the kill switch is active but only the websites in the Selective list use the VPN.

</details>

## Updates

Go to **Settings → Check for updates**. You can read through the changes before deciding whether to install. A normal manager update restarts the interface and leaves the VPN service running.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dark/update.png">
    <img src="docs/screenshots/light/update.png" alt="Example update dialog with release notes and an Update button" width="460">
  </picture>
</p>

The manager and AdGuard’s CLI are updated separately. You’ll only see a CLI update offered while disconnected. Reconnect manually afterwards.

<details>
<summary>Automatic checks, signature verification and older versions</summary>

Starting with 1.0.6, open **Settings → Check for updates** to query GitHub immediately. The button checks the manager, leaves installation up to you and shows a retry message if the request fails. The last known offer survives a failed check.

When upgrading from 1.0.5 or earlier with the VPN connected, the old firewall remains in place. AVM reports its kill switch as off until the new rules can be verified. With the tunnel online, turn the kill switch on in AVM to apply and verify the new policy. Check `avm status` before relying on it.

At startup and after the computer wakes from sleep, the app checks GitHub for a stable release if at least six hours have passed since its last attempt. Time asleep or powered off counts. During uninterrupted use it checks daily. The app waits for a verified connection or an ordinary disconnected state before checking. When disconnected, GitHub can see your regular public IP. No account, location or settings are sent. The check time and version are cached under avm/release.json in the desktop cache. Versions through 1.0.2 need one manual upgrade to 1.7.5. Later updates appear in the window and tray. Click the notice to review the release notes, select Update and approve installation through the system prompt. The desktop downloads the package, signed provenance and a temporary checksum-pinned GitHub CLI verifier. No GitHub account is needed. The interface restarts after success. The tunnel service stays running during a normal upgrade. If verification fails, the installer stops. See [security notes](SECURITY.md).

CLI update offers come from disconnected CLI status and are shown only while disconnected. The idle monitor caches a disconnected result for up to two minutes. An explicit status request or an account or connection change triggers fresh checks.

</details>

## Network policy

You shouldn’t have to disconnect the VPN just to print a document. **Allow local network** and **Tailscale** are separate settings, so you can leave one enabled and turn the other off.

The kill switch is on by default for new installations. It requires both nftables and the legacy IPv4 and IPv6 iptables kernel interfaces, including cgroup matching. The package installs the tools without changing the default firewall backend or replacing any routes. The second filter uses its own AVM_ROUTE_V1 chain. A protected connection will not start unless both filters verify. Once installed, the firewall’s output drop policy stays in place if the connection attempt fails. If the policy itself fails to install, it can’t protect you. It doesn’t cover boot, initial authentication, installation or an intentional disconnect. The policy check can’t detect every possible extra accept rule.

Login startup is optional. The app opens in the tray unless setup, sign-in or recovery needs attention. To reopen the window, launch the app again or choose **Open AdGuard VPN Manager** from the tray. Monitoring and connection requests can each prompt for authorization. Existing passwordless rules for `vpn-on` don’t authorize the manager. Never grant blanket passwordless access to the helper or `pkexec`.

### Kill switch exceptions

Settings apply to the machine-wide output filter. With a protected connection, changing either setting replaces the filter in one nftables transaction. Otherwise the choices are saved for the next guarded connection. They do not change routing when the guard is disabled. After upgrading from an older build, reconnect once to activate the new policy.

- **Allow local network** defaults to on. Allows private IPv4, unique-local IPv6, link-local and multicast destinations. Turning it off removes those direct exceptions. Local DNS, printers, discovery and direct access to home servers can stop working. This is an outbound filter. It does not block incoming connections or isolate devices reachable through the tunnel or tailnet.
- **Tailscale** defaults to Auto. A running tailscaled service with an identifiable systemd cgroup receives an exception for its daemon and tailscale0. An absent or stopped service does not delay login or get started by the manager. The tray monitor checks the cgroup on each poll (normally every eight seconds). It refreshes the Tailscale chain atomically on changes. Keep the tray running for this behavior. After quitting the interface the installed rules remain until reopened or reconnected.
- **Off** removes both Tailscale exceptions and blocks direct output on tailscale0. It does not stop the daemon or prevent it from using otherwise allowed routes. Local network access and Tailscale are independent.

The dedicated avm.slice permits direct traffic from the VPN service without reading historical endpoints. Other exceptions are loopback, tun0, DHCP and IPv6 neighbor discovery. The manager assumes exclusive use of tun0. The manager enforces TUN, automatic routing, unchanged system DNS by default, crash reports off and the release channel before connecting. Before starting the tunnel it also disables anonymized usage reporting. CLI output can change between releases. Missing fields or a failed settings readback stop the connection. This check does not cover initial installation or sign-in. It does not import the legacy profile. Automatic connection waits up to 30 seconds for a default IPv4 route. A timeout skips startup without installing a guard. Connection validation uses api.ipify.org over tun0. No personal hostnames or IP addresses are needed.

## Local recovery and removal

If connection fails, wait for status to refresh. Disconnect explicitly to restore ordinary internet access. From a local console the equivalent command is

    sudo /usr/lib/avm/backend off

The helper also accepts `status` and, for example, `on Toronto on`. If the service cannot stop cleanly, inspect systemctl status avm-tunnel.service and sudo nft list table inet avm_guard. Use the manager’s disconnect command to release both filters.

Turn off Connect at login, disconnect, sign out and quit the tray application before removal.

    sudo apt remove adguard-vpn-manager

Removal keeps the shared vendor CLI, profile and preferences. A user autostart file at ~/.config/autostart/avm.desktop stays if enabled.

## Check the manager connection

Run `avm status` in a terminal, or `avm status --json` for the backend fields. Both use the same authorization as the tray and can prompt for administrator approval. Neither opens the desktop window. The personal `adguardvpn-cli status` command and its default root profile use separate data directories.

The connected city comes from AdGuard. A requested location alone stays unconfirmed. The tunnel IPv4 check verifies connectivity independently and does not geolocate your IP. In scripts, check for `"mode": "online"` in the JSON. A successful status query can report an offline VPN.

## Automatic recovery

If the VPN drops, you shouldn’t have to turn off the kill switch to get back online. Once a protected connection has been verified, the manager can restart the tunnel in the background. If you’ve chosen a city, it retries that city. **Fastest available** lets AdGuard choose again.

The manager waits for a default network route and gives AdGuard at least ten seconds to recover. It checks internet access through the tunnel every two minutes and after a network change or a long pause such as sleep. If the IP check fails, it also tries an HTTPS request to GitHub through the tunnel, even with the interface closed. A single failed IP check won’t trigger a restart. Repeated attempts are spaced farther apart, up to five minutes.

**Disconnect** cancels recovery, even if stopping the tunnel fails. Switching off the kill switch also ends recovery. Quitting the interface leaves recovery running, but desktop alerts require the interface or tray. The alerts don’t include your IP, location or account details.

If you’re behind a hotel or airport sign-in page, the kill switch may block it. The app won’t silently open the network for you. Disconnect only if you’re comfortable allowing direct traffic, then sign in and reconnect.

## Monitoring a connected tunnel

The tray checks the service, process, interface, IPv4 route and guard on each poll. It checks the public IPv4 address via api.ipify.org bound to tun0 in a background worker, initially and roughly every 30 seconds. Checking connection means internet access has not yet been verified. The line below shows the latest kill switch check. Active means the session is armed and both firewall layers matched, off means the firewall is absent and recovery is disarmed, and unverified means the app couldn’t confirm protection. A fresh terminal status command still probes tun0 and can take up to the network timeout. These checks sample connectivity and cannot rule out transient leaks.

The CLI can take 27 seconds to report a city. Tracing showed attempts to bind to the physical Wi-Fi interface before it contacted the local VPN socket. The manager grants no new network exception. A single background CLI lookup gets up to 45 seconds. Confirmed cities are shared under /run/avm for the same interface index, PID and process start time. Refresh starts after four minutes. A slow or failed refresh keeps the last confirmed city for that tunnel. A replacement tunnel requires a new confirmation. Until then, the window and tray can display the explicit destination from the running tunnel process. Hover over the connection details to see when confirmation is pending. The status helper keeps requested_location separate from the confirmed city. Standalone status refreshes a missing or stale city, allowing up to 45 seconds for AdGuard before the normal connectivity checks. If the tray is already looking up the city, status shares its result. A city lookup never holds the VPN command lock.

The application, desktop launcher and icon share the ID `io.github.squijello.VpnManager`. If you pinned the older `avm.desktop` shortcut, you may need to pin it again. The login file stays at `~/.config/autostart/avm.desktop` so existing preferences continue working.

## Build from source

Use a recent GitHub CLI with `gh attestation trusted-root` support and network access to obtain the verification roots during packaging.

```bash
python3 -m unittest -v
bash build.sh
(cd dist && sha256sum -c SHA256SUMS)
```

## Validation and releases

Push and pull request builds run unit tests, package the app, install it, exercise simulated UI states under Xvfb and remove it. Release builds publish the tested package and SHA-256 file together. No live credentials belong in CI.

Before deployment verify browser login, observed city and public IP, IPv4 and IPv6 routing, local and tailnet DNS and access, tray reopen, intentional disconnect, connection failure, unexpected tunnel loss, reboot and removal in a VM. Check for direct traffic from outside the tunnel using an independent network capture. Mock tests alone cannot establish these properties.

See [release checks](RELEASE-CHECKS.md) for test coverage and remaining limits.

## Licence

The manager and original artwork are distributed under [`GPL-3.0-only`](LICENSE). See [COPYRIGHT](COPYRIGHT). The separately installed AdGuard VPN CLI and vendor trademarks are excluded.
