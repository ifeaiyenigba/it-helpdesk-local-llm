# IT Help Desk Documentation

Current version: 1.8.0. Last updated: 22 December 2026.

## What is built
- Staff-first, account-free request page with picture tiles and submission within 3 clicks.
- Smart Fill on the server: local Qwen2.5 0.5B through Ollama, offline rules fallback, first-person ticket wording.
- Ticket tracking and replies by ticket code plus email or phone.
- Agent and admin dashboard, assignment, statuses, public comments, internal notes, attachments, SLA warnings, search, saved views, canned responses, knowledge base, poster and satisfaction ratings.
- Docker deployment with ticketing and Ollama containers, persistent data folder, health endpoint, updater and rollback.
- Windows batch deployment as an alternative.

## Documentation map
- `01-STAFF-GUIDE.md`: what staff do.
- `02-ADMIN-AND-AGENT-GUIDE.md`: daily IT operation.
- `03-DEPLOYMENT-UPDATE-BACKUP.md`: install, move, update, backup and restore.
- `04-ARCHITECTURE-AND-DATA.md`: how the system works.
- `05-TROUBLESHOOTING.md`: known errors and fixes.
- `06-SECURITY-AND-OPERATIONS.md`: safe running rules.
- `07-GO-LIVE-TEST-CHECKLIST.md`: tests before staff rollout.

## Still left before full rollout
1. Confirm Qwen model inside Ollama container and `/health` shows LLM ready.
2. Consolidate the running copy into one permanent folder, preferably `C:\ITTicketing`, preserving `data`.
3. Reserve a fixed server IP and allow port 8080 through Windows Firewall on Private networks.
4. Change default admin password and create named agent accounts.
5. Test staff submission, tracking, replies, attachments and Smart Fill from phone and another PC.
6. Test backup and restore.
7. Print poster, bookmark staff link, send staff announcement.
8. Confirm branch reachability. Other sites need LAN routing or VPN, not public port forwarding.
9. Optional: SMTP email, WhatsApp button, QR code on poster, weekly report export, automatic backup schedule.

## Later feature candidates
- Email to ticket, Microsoft Teams or WhatsApp notifications.
- Asset register linked to tickets.
- Recurring maintenance tasks.
- Approval workflow for access requests.
- Reports by branch, category, agent and SLA.
- HTTPS reverse proxy if access expands beyond trusted LAN or VPN.
