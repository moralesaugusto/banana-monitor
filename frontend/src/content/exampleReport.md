7 problems, 4 urgent, 7 of 8 hosts have data.

## Main problems

- **Urgent**: **312 failed SSH logins for root in 24 hours.** Found on: web-legacy (192.168.50.31).
- **Urgent**: **A device does not answer.** Found on: backup (192.168.50.50). Whoever uses it cannot reach it now. To fix it: Check that the host is on and connected, and that the service is running.
- **Urgent**: **Apache 2.4.49 is open to path traversal (CVE-2021-41773).** Found on: web-legacy (192.168.50.31).
- **Urgent**: **Backups stopped: the host is down.** Found on: backup (192.168.50.50).
- **Soon**: **Updates are waiting to be installed.** Found on: pve-01 (192.168.50.5). Until they are installed, the problems they fix stay open on the host. To fix it: Debian and Ubuntu: sudo apt update && sudo apt upgrade. Fedora: sudo dnf upgrade. Windows: Settings > Windows Update.
- **Soon**: **Volume 1 is 91% full.** Found on: nas (192.168.50.10).
- **Later**: **Admin page offers TLS 1.0.** Found on: edge-router (192.168.50.1).

## Analysis

Fix web-legacy first. Its Apache version has a known critical hole, and something inside the network is
guessing its root password. Update Apache or take port 80 offline today, and find out which machine is behind the failed logins.

Then bring the backup host back, because nothing has been backed up for 3 days. The updates on pve-01 and the space on the NAS can wait until this week.

This run could not see inside home-assistant, so it may have problems nobody has found.

## Changes since last report

No earlier report for this scope to compare with.

## Coverage

7 of 8 hosts have OS, patch or other data recorded.

Not assessed (nothing was recorded; this is not the same as clean):

- home-assistant (192.168.50.40), up

Generated 2026-12-19T16:09:08+00:00 UTC.

## Summary

- Devices: 8 (6 up, 1 partial, 1 down, 0 unknown)
- Services: 11 (9 up, 0 degraded, 2 down, 0 unknown)
- Active alerts: 1

## Networks

| Name | CIDR | VLAN |
|---|---|---|
| Office LAN | 192.168.50.0/24 | - |

## Devices

| Name | IP | Type | OS | Updates | Network | Status | Services | Findings |
|---|---|---|---|---|---|---|---|---|
| backup | 192.168.50.50 | linux | Not checked | Not checked | Office LAN | down | 1 | high |
| dns-01 | 192.168.50.12 | linux | Debian 13 | Up to date | Office LAN | up | 1 | no problems |
| edge-router | 192.168.50.1 | network_equipment | Not checked | Not checked | Office LAN | up | 1 | low |
| home-assistant | 192.168.50.40 | linux | Not checked | Not checked | Office LAN | up | 1 | none recorded |
| media | 192.168.50.20 | linux | Ubuntu 24.04 | Up to date | Office LAN | up | 1 | no problems |
| nas | 192.168.50.10 | linux | Debian 12 | Not checked | Office LAN | up | 2 | medium |
| pve-01 | 192.168.50.5 | proxmox_node | Proxmox VE 9.1 (Debian 13) | 14 pending updates | Office LAN | up | 2 | medium |
| web-legacy | 192.168.50.31 | linux | CentOS 7 (no longer supported) | Not checked | Office LAN | degraded | 2 | critical |

## Vulnerabilities and security

| Severity | Host | Finding | Detail | Source | Observed |
|---|---|---|---|---|---|
| critical | web-legacy (192.168.50.31) | Apache 2.4.49 is open to path traversal (CVE-2021-41773) | The server reports version 2.4.49. Update to a current 2.4 release. | Health Inspector (Bellaco) | 2026-12-19 16:00 |
| high | web-legacy (192.168.50.31) | 312 failed SSH logins for root in 24 hours | All from one internal address. No successful login followed. | Security Investigator (Sinverguenza) | 2026-12-19 16:00 |
| low | edge-router (192.168.50.1) | Admin page offers TLS 1.0 | Turn off TLS 1.0 and 1.1. | Health Inspector (Bellaco) | 2026-12-19 16:00 |

## Patch status

| Severity | Host | Finding | Detail | Source | Observed |
|---|---|---|---|---|---|
| medium | pve-01 (192.168.50.5) | 14 pending updates | 3 of them are security updates. A reboot is needed after the kernel update. | Health Inspector (Bellaco) | 2026-12-19 16:00 |
| info | dns-01 (192.168.50.12) | Up to date | - | Health Inspector (Bellaco) | 2026-12-19 16:00 |
| info | media (192.168.50.20) | Up to date | - | Health Inspector (Bellaco) | 2026-12-19 16:00 |

## Performance and health

| Severity | Host | Finding | Detail | Source | Observed |
|---|---|---|---|---|---|
| high | backup (192.168.50.50) | Backups stopped: the host is down | Last successful backup was 3 days ago. | Health Inspector (Bellaco) | 2026-12-19 16:00 |
| medium | nas (192.168.50.10) | Volume 1 is 91% full | At the current growth it is full in about 3 weeks. | Health Inspector (Bellaco) | 2026-12-19 16:00 |

## Services by host

### backup (192.168.50.50)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| Backup server | https | 8007 | Proxmox Backup | down |

### dns-01 (192.168.50.12)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| AdGuard Home | http | 3000 | AdGuard Home | up |

### edge-router (192.168.50.1)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| Router admin | https | 443 | lighttpd 1.4 | up |

### home-assistant (192.168.50.40)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| Home Assistant | http | 8123 | aiohttp | up |

### media (192.168.50.20)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| Jellyfin | http | 8096 | Jellyfin 10.10 | up |

### nas (192.168.50.10)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| File shares | tcp | 445 | Samba 4.21 | up |
| NAS web | https | 5001 | nginx 1.26 | up |

### pve-01 (192.168.50.5)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| pve-01 SSH | tcp | 22 | OpenSSH 10.0 | up |
| Proxmox web | https | 8006 | Proxmox VE 9.1 | up |

### web-legacy (192.168.50.31)

| Service | Type | Port | Fingerprint | Status |
|---|---|---|---|---|
| web-legacy FTP | tcp | 21 | vsftpd 3.0 | down |
| Intranet | http | 80 | Apache 2.4.49 | up |


## Active alerts

| Rule | Entity | State | Since |
|---|---|---|---|
| Device down | device backup | firing | 2026-12-16T16:09:07+00:00 |

## Needs attention

- backup is down
- web-legacy is degraded
- backup: Backup server on port 8007 is down
- web-legacy: web-legacy FTP on port 21 is down
