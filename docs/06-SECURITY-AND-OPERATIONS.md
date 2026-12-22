# Security and Operations

- Keep the system on LAN or VPN. Do not port-forward 8080 to the public internet.
- Change default admin password and use named agent accounts.
- Staff must never put passwords in tickets.
- Back up `data` regularly and test restore.
- Keep Docker Desktop and Windows updated.
- Reserve a fixed IP for the server.
- Review admin accounts monthly.
- Internal notes are private to IT, public comments are visible to the requester.
- If remote branch access grows, add VPN or an HTTPS reverse proxy with proper authentication before wider exposure.
- Record version, date, tester and result for every update.
