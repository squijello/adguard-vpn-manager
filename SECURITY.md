# Security notes

This unofficial beta changes system-wide networking. Use a trusted single-user computer and a local console. The active profile and its subscription are shared across authorized desktop accounts.

## Privilege boundary

The GTK interface runs as the desktop user. PolicyKit authorizes a fixed control helper. Optional enrollment permits any program in the enrolled active local session to disconnect or change protection. Account operations, installation, updates and enrollment still require administrator approval. The app grants no sudo rules. Legacy rules require separate review.

The manager checks root ownership and write restrictions along the CLI path before privileged execution. Direct files and one trusted file symlink are supported. Review any refusal before proceeding. Never make an untrusted executable privileged simply to clear a warning.

Package configuration and backend startup restrict manager directories to 0700 and known config, cache, log and PID files to 0600. The tunnel service uses umask 0077. The manager rejects links or unexpected owners in those paths. It does not recursively change home directories. Removing the package keeps the manager profile and shared CLI.

## Software supply chain

The installer is pinned to AdguardTeam/AdGuardVPNCLI commit ec31dc136b755184ec84c3adcd7ec58aa70d6fe0, scripts/release/install.sh, SHA-256 66a1e4729697e89f84bf699818215365fbe17862c7e961282143ce59d160afe9. It identifies its release as 1.8.3. Check the revision, downloaded packages and upstream security notices before updating the pin. The digest covers the shell script only. The script retrieves the vendor archive and runs vendor post-installation code as root. CLI updates also rely on the vendor. No vendor binary is distributed here.

## Limits

Startup, sign-in and intentional disconnect allow ordinary internet. The firewall covers host output and always permits the VPN service and can allow private networks and the active Tailscale service according to Settings. It assumes exclusive use of tun0. Local DNS can travel outside the tunnel. The app contacts api.ipify.org through the tunnel for IPv4 verification. A cached IP does not prove continuous connectivity.

Report suspected security issues privately to the maintainer. Do not post credentials, device codes, configuration files, home IPs or raw logs. Before opening the repository, enable a private vulnerability reporting route and test it.
