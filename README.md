# VPN Manager for Linux

Private beta of an unofficial GTK 3 controller for AdGuard VPN CLI. Target: Ubuntu 24.04 and compatible Zorin desktops with systemd, cgroup v2, nftables and an AppIndicator host.

**Test on a disposable desktop VM first.** Live authentication, tunnel routing, disconnection, updates, Tailscale and firewall enforcement still require integration testing. Do not rely on the beta for privacy. Use a local console. The firewall affects the entire computer.

## Build and install

Run from the source directory.

    python3 -m unittest -v
    bash build.sh
    (cd dist && sha256sum -c SHA256SUMS)
    sudo apt install ./dist/adguard-vpn-manager_0.1.0~beta2_all.deb

Launch AdGuard VPN Manager from Applications. Authorize the status monitor using PolicyKit. Operations can prompt separately. If needed, Install runs AdGuard's upstream release installer from GitHub as administrator over HTTPS. The installer is not pinned. Sign in using the browser. A successful login requests a connection to Toronto by default. Settings changes the next city. The switch saves a preference. The connection detail reports the observed nftables output filter and its drop policy separately.

This package leaves legacy scripts and login units untouched. When the original firewall table or an unmanaged tun0 is detected, the interface shows Managed elsewhere and skips CLI status queries. This does not verify the other VPN. Do not activate both managers. Disconnect the old VPN and disable its automatic startup before testing on a machine with existing scripts. The new root profile lives in /var/lib/avm. The CLI executable is shared. Updating it affects other profiles too. Only update while intentionally disconnected. Sign out is under Settings while disconnected. Reconnect manually after an update.

## Optional passwordless controls

In Settings open Passwordless controls and choose Allow or Revoke. Authenticate the change and restart the interface. On a local console the equivalent commands are:

    sudo /usr/lib/avm/access allow
    sudo /usr/lib/avm/access revoke

Choose one command. This permission persists across upgrades. Any program in the enrolled active local account can check status, start or stop the machine-wide VPN and turn off the firewall guard. Only enroll a trusted account. The rule checks the polkit subject and exact control executable. Other accounts and inactive or remote sessions retain normal authorization. Account actions, enrollment, CLI installation and updates use separate privileged paths. Revoke before deleting or renaming the user. Already running monitors must exit to end their existing authorization. Package removal deletes the generated rules.

## Network policy

The guard is enabled by default on connection. It installs an output drop policy before starting the tunnel and preserves it after a failed attempt once installed. A failure to install the policy cannot provide protection. The guard does not cover boot, initial authentication, intentional disconnect, or installation. Login startup is opt-in. The interface starts in the tray on login and opens if setup, sign-in or connection recovery needs attention. Close the window with X to keep the tray and status monitor running. Launch AdGuard VPN Manager from Applications or choose Open AdGuard VPN Manager in the tray to show the same window again. Quit interface stops the GUI and monitor without requesting a VPN disconnect. The status monitor and connection request can each prompt for administrator authorization. Existing passwordless rules for vpn-on do not authorize the new helper. Never grant blanket passwordless access to the helper or pkexec.

The dedicated avm.slice permits direct traffic from the VPN service without reading historical endpoints. Other exceptions include loopback, tun0, tailscale0, the running tailscaled service, private/link-local and multicast destinations and DHCP. These exceptions allow local DNS and Tailscale traffic outside the VPN. Restarting tailscaled can require reconnecting. The manager assumes exclusive use of tun0. The manager enforces TUN, automatic routing, unchanged system DNS, crash reports off and the release channel before connecting. Before starting the tunnel it also disables anonymized usage reporting. The manager targets the configuration fields and commands reported by CLI 1.7.12. Missing fields or a failed settings readback stop the connection. This check does not cover initial installation or sign-in. It does not import the legacy profile. Automatic connection waits up to 30 seconds for a default IPv4 route and, when installed, active Tailscale. A timeout skips startup without installing a guard. Connection validation uses api.ipify.org over tun0. No personal hostnames or IP addresses are needed.

## Local recovery and removal

If connection fails, wait for status to refresh. Disconnect explicitly to restore ordinary internet access. From a local console the equivalent command is

    sudo /usr/lib/avm/backend off

Other helper commands are status and on Toronto on. If the service cannot stop cleanly, inspect systemctl status avm-tunnel.service and sudo nft list table inet avm_guard. Removing the guard permits direct Internet access.

Turn off Connect at login, disconnect, sign out and quit the tray application before removal.

    sudo apt remove adguard-vpn-manager

Removal keeps the shared vendor CLI, profile and preferences. A user autostart file at ~/.config/autostart/avm.desktop stays if enabled.

## Validation and releases

Push and pull request builds run unit tests, package the app, install it, exercise simulated UI states under Xvfb and remove it. A matching v-prefixed version tag also publishes the package and SHA-256 file. No live credentials belong in CI.

Before deployment verify browser login, observed city and public IP, IPv4 and IPv6 routing, local and tailnet DNS and access, tray reopen, intentional disconnect, connection failure, unexpected tunnel loss, reboot and removal in a VM. Check for direct traffic from outside the tunnel using an independent network capture. Mock tests alone cannot establish these properties.

## Monitoring a connected tunnel

The tray rechecks the service, AdGuard executable in the unit cgroup, interface, IPv4 route and guard table on each poll. It reuses city, update and IP details for up to five minutes for the same interface index and process. A fresh status command bypasses that cache. When AdGuard's connected status query takes over three seconds, the manager requires a successful IPv4 probe bound to tun0 and rechecks the tunnel identity. It can use a complete connection line emitted before the timeout. A partial line cannot confirm the city. While connected, the tray gives a slow city lookup another 45 seconds in the background without holding the control lock. Results apply only to the same tunnel. An inconclusive lookup leaves the city unconfirmed and retries after a minute. This is a point-in-time connectivity check, not a continuous leak test. Without a live managed tunnel, the normal CLI timeout still applies.


## Beta 2 checks

Green indicates a managed tunnel with an output drop policy. Amber calls for attention, including a connected tunnel with the switch off. Gray indicates no confirmed connection. The drop policy check cannot detect every possible extra accept rule. When disconnected the switch sets the next connection preference. While connected it reflects the live policy. The interface follows the desktop GTK theme.

The desktop test on Alpha 12 observed a successful standalone status command taking 27 seconds. Its cause is undetermined. No exception for the status command has been added to the firewall. Beta 2 still needs a live Zorin check of tray rendering, CLI timing, browser authentication on a clean profile and a real vendor update. The CI reinstall test checks package state without downloading the vendor CLI.


The application, desktop launcher and icon share the ID io.github.squijello.VpnManager. A pinned shortcut to avm.desktop may need to be replaced. The user login file remains at ~/.config/autostart/avm.desktop so existing startup preferences continue working. The tray uses separate small icons. All artwork is original. During a slow city lookup the window displays the verified connection details and adds the city when confirmed.
