---
name: local-audit
description: "Audit local Linux setup (Brain machine) for misconfigurations and exposed secrets. Read-only. Triggered by: 'security audit', 'check my setup', '/security-check', or scheduled cron."
version: 1.2.0
author: James Putman
license: MIT
metadata:
  hermes:
    tags: [security, audit, linux, defensive, read-only]
    related_skills: []
---

# Local Security Audit

This skill performs a read-only audit of the local Linux machine (the Brain machine) to identify potential security misconfigurations and exposed secrets. It is designed to be triggered on-demand or as a scheduled cron job.

## When to Use This Skill

Trigger when the user:
- asks for a "security audit"
- asks to "check my setup"
- uses the command "/security-check"
- when scheduled as a cron job

## Behavior

The skill will execute a companion script `~/.hermes/scripts/security-scan.sh` and interpret its structured output to generate a security report. The script performs the following read-only checks:

1.  **Secret file permissions**: Checks permissions of `.env` files, `~/.ssh/` directory, private/public SSH keys, and `~/.claude/.credentials.json`.
2.  **World-writable in $HOME**: Identifies world-writable files in the home directory, excluding common development and cache directories.
3.  **Listening services**: Lists listening TCP services and flags any bind that is *not* on a trusted address (loopback `127.0.0.0/8`, IPv6 `::1`, Tailscale `100.85.117.110`, Tailscale IPv6 `fd7a:115c:a1e0::*`) AND on a port outside the allowlist (22, 53, 2586, 3000, 7681, 8080, 9119, 9120, 11434, 22000). Specifically also checks Ollama (port 11434) is loopback only.
4.  **Docker container exposure**: Reports any Docker containers binding to `0.0.0.0:` on ports not in the allowlist.
5.  **Secret leaks in tracked git files**: Searches for common API key patterns (e.g., `sk-`, `ghp_`, `AIza`, `pplx-`, `xoxb-`) in tracked git files within specified repositories. Filters out obvious placeholders (`xxxx`, `abcdefghij`, `EXAMPLE`, `PLACEHOLDER`, `REDACTED`, `YOUR_KEY`, `FAKE`). Also flags tracked `.env` files.
6.  **Sudoers / privilege drift**: Lists passwordless sudo grants and members of the `sudo` group, flagging unexpected entries.
7.  **Cron + systemd timer review**: Lists user and system cron jobs and systemd timers, flagging any whose scripts live under world-writable paths or outside standard system/user directories.
8.  **Stale auth tokens**: Notes the last-modified date of `~/.claude/.credentials.json`, `~/.hermes/auth/`, and `~/.config/gh/hosts.yml`, flagging if older than 180 days.
9.  **Open SSH config drift**: Checks `/etc/ssh/sshd_config` for `PermitRootLogin yes` or `PasswordAuthentication yes`.
10. **Ollama pull-from-internet risk**: Confirms `OLLAMA_HOST` is not set to `0.0.0.0:*` in `/etc/systemd/system/ollama.service.d/*.conf`.
11. **Kernel CVE — Dirty Frag (CVE-2026-43284 / CVE-2026-43500)**: Checks kernel version against affected ranges (4.11–5.10.254, 5.12–5.15.204, 5.16–6.1.170, 6.2–6.6.137, 6.7–6.12.86, 6.13–6.18.27, 7.0–7.0.4). If vulnerable: checks whether `esp4`, `esp6`, `rxrpc`, `xfrm_algo`, `xfrm_user` modules are loaded (→ CRITICAL) or just present (→ WARNING). Checks for existing `/etc/modprobe.d/disable-dirtyfrag.conf` blacklist (→ all-clear). CVSS 7.8 HIGH — local privilege escalation via kernel networking/memory-fragment handling.

The agent will then synthesize these findings into a structured Markdown report.

## Output Contract

The skill must produce a structured Markdown report in the following format:

```
# Security Audit — <ISO date>

## Critical (act today)
- ...

## Warning (act this week)
- ...

## Info (acknowledge)
- ...

## All-clear checks
- ...
```

If no Critical or Warning findings, the final agent message ends with `[SILENT]` so cron suppresses delivery.

## Boundaries

-   **Read-only**: This skill only performs checks and reports findings. It does not modify any files or system configurations.
-   **No new dependencies**: Relies on existing system tools like `find`, `ss`, `docker`, `git`, `grep`, `systemctl`, `getent`, `crontab`, `sudo`.
-   **No privileged commands**: Does not execute any commands requiring `sudo` itself, but uses `sudo -n -l` to check `sudoers` configuration.
