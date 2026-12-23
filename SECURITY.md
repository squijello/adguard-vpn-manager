# Security notes

This unofficial desktop app changes system-wide networking. Use a trusted single-user computer and a local console. The active profile and its subscription are shared across authorized desktop accounts.

## Privilege boundary

The GTK interface runs as the desktop user. PolicyKit authorizes a fixed control helper. Optional enrollment permits any program in the enrolled active local session to disconnect or change protection. Enrolling with 1.1.0 also lets that session view DNS and website lists via a separate read-only helper. From 1.4.2, choosing Allow includes a fixed account viewer that reveals the full email and subscription to programs in that active local session. Older grants keep their existing scope. Profile changes, signing in or out, installation, updates and enrollment still require administrator approval. A custom DNS device ID and website names can appear in process arguments during configuration. The app grants no sudo rules. Legacy rules require separate review.

The manager checks root ownership and write restrictions along the CLI path before privileged execution. Direct files and one trusted file symlink are supported. Review any refusal before proceeding. Never make an untrusted executable privileged simply to clear a warning.

Package configuration and backend startup restrict manager directories to 0700 and known config, cache, log and PID files to 0600. The tunnel service uses umask 0077. The manager rejects links or unexpected owners in those paths. It does not recursively change home directories. Removing the package keeps the manager profile and shared CLI.

## Software supply chain

The installer is pinned to AdguardTeam/AdGuardVPNCLI commit ec31dc136b755184ec84c3adcd7ec58aa70d6fe0, scripts/release/install.sh, SHA-256 66a1e4729697e89f84bf699818215365fbe17862c7e961282143ce59d160afe9. It identifies its release as 1.8.3. Check the revision, downloaded packages and upstream security notices before updating the pin. The digest covers the shell script only. The script retrieves the vendor archive and runs vendor post-installation code as root. CLI updates also rely on the vendor. No vendor binary is distributed here.

## Limits

Startup, sign-in and intentional disconnect allow ordinary internet. The firewall covers host output and always permits the VPN service and can allow private networks and the active Tailscale service according to Settings. It assumes exclusive use of tun0. Local DNS can travel outside the tunnel. The VPN service can send traffic directly. General exclusions and unlisted destinations in Selective mode can therefore expose the regular IP even with the guard active. The app binds its api.ipify.org IPv4 check to tun0. Its result describes that request only. A cached IP does not prove continuous connectivity.

The root-owned avm-guard.service listens for kernel table deletion events and polls every second during an armed session. Recovery exclusively creates a missing manager table. An existing table with altered rules is left alone. The independent iptables-legacy and ip6tables-legacy OUTPUT chains check the selected egress interface and service cgroups, even while the nftables table is missing. They return permitted traffic to the host policy. Emergency exceptions include DHCP client ports for root and systemd-network, and IPv6 discovery. The primary filter applies additional packet checks. The backup does not change routing tables or cover forwarded traffic. The service does not protect against both filters being disabled, privileged interference or changing exception settings outside the manager. Do not persist session rules with a firewall save service. Intentional disconnect and disabling the kill switch release both layers.

Protected-session recovery uses a separate worker in the existing firewall service. The root-owned /run/avm/reconnect marker records eligibility for this boot. A failed initial connection, a temporary firewall or saved preferences alone cannot enable it. The worker checks the live filters, CLI trust, saved destination and tunnel ownership before requesting a restart of the fixed manager unit. It never calls the ordinary disconnect action or changes firewall policy. Network changes and long pauses can trigger a fresh tunnel-bound IPv4 check against the same provider used by the interface. A prolonged failure of that check after a network transition can cause a restart even if the tunnel is working. Physical suspend and resume behaviour depends on the host.

The location stars are stored in the desktop preferences. The interface reads tunnel counters only while Connection details is open and keeps no traffic history. The optional diagnostic report uses fixed status labels and a validated manager version. It omits raw errors, logs, timestamps, interface identifiers, IP addresses, locations, account data, DNS settings, exclusions, duration and traffic totals. The app previews the report, then saves only to a user-selected local path with owner-only permissions. A synchronized folder may upload files independently.

Report suspected security issues privately to the maintainer. Do not post credentials, device codes, configuration files, home IPs or raw logs. Use the Security tab’s private reporting option when available. If unavailable, open an issue asking for a private contact without disclosing technical details.

## Repair of a user-owned CLI

First-run setup checks the CLI before it can disable legacy startup. Repair supports a root-owned absolute link from /usr/local/bin/adguardvpn-cli to /opt/adguardvpn_cli/adguardvpn-cli. The GUI uses a temporary GnuPG home, retrieves the [vendor key](https://github.com/AdguardTeam/AdGuardVPNCLI#verify-releases) from keys.openpgp.org and requires one successful VALIDSIG from 28645AC9776EC4C00BCE2AFC0FE641E7235E2EC6. It runs as the desktop user.

The independent root authorization boundary is a hardcoded SHA-256 allowlist covering only 69abfcc6ca2e0c80236f59d06ca565ab59edfca912ceba3eab401c93a890f683 (CLI 1.7.12, signature and digest reported during laptop testing). Reproduce the digest from a verified vendor release before public distribution. The administrator-only helper accepts no caller-selected paths or hashes. It checks a fresh read, stages only matching bytes in a new file, rechecks the staged file and exchanges directories atomically. It never executes the original file or changes its ownership. Routine passwordless controls cannot authorize this operation.

The former directory is retained under /opt/.avm-before-*/adguardvpn_cli in a root-private folder. Treat its contents as untrusted. Its signature and optional bash-completion.sh remain there, so integrations sourcing that script from the old path may need reconfiguration. No profiles or login jobs are moved. The exchange does not restart or attest an already-running tunnel.

## Connection status and location data

The DNS viewer always goes through the same fixed, authorized profile-view operation. On an active manager tunnel the viewer may return the validated saved routing profile, explicitly labelled as saved. The helper checks the tunnel identity again before returning. No profile data travels over the status pipe. No new profile cache is written. Live checks before changes, acknowledgement, rollback and connection never use this display path.

Opening Settings sends a fixed Q byte over the authorized monitor pipe. The reply contains only the post-quantum preference or an unavailable result. Changing that setting requires administrator approval. The account helper checks that the VPN is disconnected and the guard inactive before requesting license details. It returns selected fields only. The interface clears them when leaving the page, hiding the window or reconnecting. Installation removes the old 1.4.2 subscription cache from /var/lib/avm/subscription.json.

The interface sends a single fixed L byte over the authorized monitor pipe to request a background refresh. This requires no additional authentication prompt. The monitor checks for an unguarded, signed-in, disconnected state first. The fixed locations action is available to the same authorized local accounts as status. It accepts no user-supplied CLI arguments. The helper checks for tun0 and both known firewall tables before starting a refresh. It does not change the firewall or disconnect a tunnel. The list is stored in the user's desktop cache and is treated as untrusted input. Validated names are passed as a single argument. Fastest available maps to the CLI's fixed --fastest option.

Root-private /run/avm holds a location record and advisory locks. The record can supply a display name only. Online status, active protection and update availability do not come from this record.

A live location switch requires a managed tunnel, an approved CLI path and no legacy firewall. It runs under the foreground command lock and restarts only the dedicated unit. An existing guard remains untouched. A temporary guard is removed only after a new session and tunnel-bound IPv4 connectivity are verified and the switch was requested with protection off. LAN and Tailscale exceptions still apply. City metadata is confirmed separately.

## Manager updates

The initial manual package is a trust decision. Beginning with 1.0.3, an approved in-app update downloads a temporary GitHub CLI 2.107.0 verifier from cli/cli. Its architecture-specific SHA-256 is pinned in upgrade.py. The verifier is extracted temporarily and never installed. The desktop and administrator helper independently verify GitHub Actions build provenance with packaged trust roots, the expected repository, .github/workflows/build.yml, refs/heads/main and GitHub-hosted runners. This trusts the project maintainers and the GitHub signing infrastructure. Release notes are informational. Only the signed package can be installed.

The helper accepts a numeric version and bounded bytes over standard input. It checks the package name, architecture and version, refuses downgrades, and runs dpkg without fetching dependencies. Installation requires a separate administrator approval even with passwordless VPN controls. A package manager failure can require manual repair. An expired trust root or unavailable verifier may require a manual upgrade. No installer changes the firewall to fetch an update.
