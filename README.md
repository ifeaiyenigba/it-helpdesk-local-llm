# IT Help Desk with Local LLM Smart Fill

Local-first IT ticketing for office networks. Staff send requests without accounts, IT manage the dashboard, and Smart Fill turns a rough complaint into a clear first-person ticket using a tiny local Ollama Qwen2.5 0.5B model with offline fallback.

Version: 1.0.3

## Features

- Picture-tile intake and 3-click submission
- Random-suffix tracking code
- QR poster for phone access
- Super admin setup and agent dashboard
- Internal notes and SLA warnings
- Reports with CSV export
- Daily SQLite backup with integrity check
- Health alerts
- Updater and rollback
- Login, tracking and Smart Fill rate limits
- Attachment signature checks
- Expanded smoke test

## Tech

Python standard library, SQLite, HTML/CSS/vanilla JavaScript, Ollama (optional), Docker (optional).

## Security

Run on LAN/VPN only. Do not port-forward port 8080.
