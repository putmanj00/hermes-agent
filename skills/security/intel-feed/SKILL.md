---
name: intel-feed
description: "Daily digest of security news from top 10 sources (THN, BleepingComputer, Krebs, Dark Reading, SecurityWeek, CISA, SANS ISC, Schneier, Packet Storm, Vulners). Filters for Linux/kernel/CVE content relevant to Brain machine. Triggered by daily cron or: 'security news', 'new vulnerabilities', '/security-intel'."
version: 1.0.0
author: James Putman
license: MIT
metadata:
  hermes:
    tags: [security, intel, news, cve, daily, read-only]
    related_skills: [local-audit]
---

# Daily Security Intel Feed

Fetches and summarizes security news from top 10 security sources, filtering for content relevant to Brain (Ubuntu/Linux 6.x kernel, Docker, SSH, Ollama, self-hosted services).

## When to Use This Skill

Trigger when:
- Daily cron fires (08:00 daily)
- User asks "security news", "any new vulnerabilities?", "what's new in security?", or "/security-intel"

## Behavior

1. Execute `~/.hermes/scripts/security-intel.py`
2. Review output — items are already pre-filtered by keyword relevance
3. For each item, assess: does it plausibly affect Brain or the stack (Ubuntu, Linux kernel 6.x, xfrm/IPsec, Docker containers, SSH/OpenSSH, Ollama, self-hosted web services)?
4. Produce a structured digest with severity tagging

## Severity Assessment Guide

- **High Priority** — patch/kernel update available for an active exploit or CVSS ≥ 7.0 affecting this stack. Immediate action needed.
- **Monitor** — interesting vuln in our stack but: no exploit yet, not actively exploited, or already mitigated by our posture. Watch for patch.
- **Noise** — Windows-only, macOS-only, cloud-provider-specific, or completely unrelated to our Linux/self-hosted environment. Omit from report.

## Output Contract

```
# Security Intel — <ISO date>

## High Priority (act today)
- **[Source]** Title — [link]
  Impact: <one sentence on what it means for Brain>
  Action: <specific command or step>

## Monitor (patch when available)
- **[Source]** Title — [link]
  Why relevant: <one sentence>

## Feed Status
- X/10 feeds reachable, Y items scanned, Z relevant
```

If no High Priority or Monitor items exist, append `[SILENT]` so cron suppresses Discord delivery.

## Boundaries

- Read-only: fetch and report only, no system changes
- No false urgency: only flag High Priority if the vulnerability plausibly and directly affects this machine's running software
- Skip general app-layer vulns (PHP CMS, Windows, macOS) unless they affect a service explicitly running on Brain
- Do not re-report items already covered in a prior day's digest
