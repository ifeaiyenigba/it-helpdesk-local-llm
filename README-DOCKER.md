# IT Ticketing System Docker

**Current version: 1.0.3**  
See `CHANGELOG.md` for the full update history.

This is the official local IT help desk for staff requests. Staff need no account or password. Only IT agents and admins log in.

## What is included

- Staff-first request page with picture tiles, submit within 3 clicks
- Account-free ticket tracking and replies using ticket code plus email or phone
- Smart Fill in first person using offline rules or local Qwen2.5 0.5B through Ollama
- Suggested first checks for common issues
- Printable staff poster with QR code and staff link
- Agent and admin dashboard with search, filters, saved views and SLA warnings
- Ticket statuses: Open, In Progress, On Hold, Resolved, Closed
- Public comments, internal notes, attachments, claim and assignment
- Knowledge base, canned responses and satisfaction ratings
- Reports: weekly last 7 days, monthly current month and custom date range, with CSV export
- Scheduled daily backup at 02:00 by default, keeping the latest 14 backups
- Health monitoring for ticketing and Ollama, with optional email or webhook alerts
- Documentation pack in `docs`, start with `docs/00-README-AND-ROADMAP.md`

## Links

Replace `SERVER-IP` with the fixed IP or local DNS name of the server PC.

- Staff request: `http://SERVER-IP:8080/`
- Track request: `http://SERVER-IP:8080/track`
- Help articles: `http://SERVER-IP:8080/kb`
- Poster with QR code: `http://SERVER-IP:8080/poster`
- IT login: `http://SERVER-IP:8080/login`
- Health check: `http://SERVER-IP:8080/health`

Open the poster using the same staff link you want staff to scan. The QR code encodes that exact link.

## Final build

Version reset to **1.0.0** for final release, then patched to **1.0.3** after Claude and GPT reviews. This is the production build after development builds up to 2.3.7.

Security: GPT review security fixes in 1.0.2 and 1.0.3. Login attempt limit blocks an account after 10 failed attempts in 15 minutes. Run `python test_smoke.py` for a basic smoke test.

## IT login

- Username: `admin`
- Password: `admin` for first login only

After setup, the password is the new password super admin set on the setup page. If that password is forgotten, stop ticketing, run `reset-admin.bat`, start ticketing again, login with `admin / admin`, then complete setup again.

After initial login, admin is prompted to change password and complete setup: server IP for phone QR code, optional custom DNS staff URL, backup folder and optional first IT staff account. The initial `admin` account is **super admin**. Super admin creates, resets and disables agents, admins and other super admins in **IT staff**. Regular admins can manage agents and requesters only. Reset accounts must change password at next login. IT staff are agents, tickets can be assigned to them, and they can claim unassigned tickets.

## LLM on initial setup

Smart Fill LLM is optional. Ticketing works without it using offline rules.

Local Windows, no Docker:

1. Install Ollama for Windows on the server PC.
2. Start ticketing with `start-ticketing.bat`. The start script checks Ollama, starts it if needed, and downloads `qwen2.5:0.5b` once if missing.
3. Optional manual check: `ollama list` should show `qwen2.5:0.5b`.
4. To skip LLM check, set `SKIP_LLM=1` before starting. Smart Fill then uses offline rules.
5. Login as super admin. Setup page shows Smart Fill LLM status.
6. Open `http://localhost:8080/health` and confirm LLM `ok: true` and message `LLM ready`.

Docker:

1. Start Docker package.
2. Ollama container downloads `qwen2.5:0.5b` on first start if missing.
3. Check `docker exec it-ticketing-ollama ollama list`.
4. Open `/health` and confirm LLM ready.

How it runs:

```text
Staff phone or PC -> ticketing server -> Ollama on server PC -> Smart Fill result
```

Staff devices do not install or run the LLM. The phone sends the rough complaint to ticketing, ticketing calls Ollama locally on the server, then returns title, category, priority, first-person description and suggested checks. If Ollama is stopped or model is missing, Smart Fill falls back to offline rules and shows that clearly.

## Reports

After IT login, open **Reports**.

- Weekly: last 7 days
- Monthly: current month
- Custom: choose start and end dates
- Export CSV downloads ticket-level data for the selected period

## Backup and restore

Daily backup runs inside the app at `BACKUP_TIME`, default `02:00`. Default folder is `D:\ITTicketingBackups` when drive D exists, otherwise local `backups`. Admin can change it in **Setup**. It keeps the latest 14 backups by default.

Manual backup: run `backup-ticketing.bat`.

Restore test:

1. Stop ticketing.
2. Copy a backup zip to a test folder.
3. Extract it so `data/ticketing.db` and `data/attachments` are present.
4. Start ticketing in that test folder.
5. Log in and confirm tickets and attachments open.

Copy backups off the server PC regularly. A backup only on the same PC does not protect against disk failure.

## Health alerts

The app checks Ollama every 60 seconds and records down and recovery alerts. Set one or both before starting:

- `HEALTH_ALERT_EMAIL`
- `HEALTH_ALERT_WEBHOOK`

For real email, SMTP must also be configured: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS=1`.

Run `install-health-monitor.bat` once on Windows to check ticketing itself every 5 minutes. State changes are logged in `health-alerts.log`, and webhook alerts are sent if `HEALTH_ALERT_WEBHOOK` is set in the Windows environment.

## Updating

Every update must include a version change and changelog/readme notes.

1. Download the new zip for the same package type.
2. Stop ticketing.
3. Drag the zip onto `update-ticketing.bat` in the install folder.
4. Wait for `Update complete. Version: X.Y.Z`.
5. Start ticketing again.
6. Open `/health` and confirm the new version.
7. Test staff request, Smart Fill, poster QR and one existing ticket.

The updater preserves `data`, `backups`, tickets, accounts, attachments and docs. If an update is bad, stop ticketing and run `rollback-ticketing.bat`.

## Network and security

- Reserve a fixed IP for the server PC in router DHCP.
- Allow inbound TCP `8080` in Windows Firewall on the Private profile.
- Optional DNS name example: `helpdesk.local`, pointing to the fixed server IP.
- Staff URL with DNS: `http://helpdesk.local:8080`
- Do not port-forward `8080` to the internet. Other branches need routed LAN or VPN.
- Disable sleep on the server PC.

## Troubleshooting

- Smart Fill says offline rules: check `/health`. If LLM is not ok, confirm Ollama is running and `qwen2.5:0.5b` is installed.
- Phone cannot open link: phone must be on same Wi-Fi or VPN, use server IP not `localhost`, check Firewall.
- QR scans wrong address: open `/poster` using the correct staff IP or DNS name, then print again.
- Port 8080 busy: stop the other app or Docker copy before starting this one. Do not run Local Windows and Docker on the same port at the same time.

## Docker install

Requirements:

- Docker Desktop installed and running
- Port `8080` free on the host

Install or update:

1. Unzip into a permanent folder, for example `C:\ITTicketing`.
2. Keep existing `data` and `backups` folders if updating.
3. Run `docker-start.bat` for first start, or `docker-update.bat` after an update.
4. Open `http://localhost:8080/health`.
5. Confirm version `1.0.3` and LLM ready.
6. Staff use `http://SERVER-IP:8080/`.

Docker layout:

- `ticketing` container serves port `8080`
- `ollama` container runs beside ticketing at internal `http://ollama:11434`
- Ollama has no host port mapping, so it does not clash with Windows Ollama on `11434`
- Database and attachments persist in host `./data`
- Backups persist in host `./backups`
- Qwen2.5 0.5B downloads into the Ollama volume on first start if missing

Useful commands:

```bat
docker compose ps
docker exec it-ticketing-ollama ollama list
docker exec it-ticketing-ollama ollama pull qwen2.5:0.5b
docker-stop.bat
```

Never run `docker compose down -v` for normal updates. It deletes the Ollama model volume.


## DNS resolution guide

DNS is a phonebook. It turns a friendly name into the server IP address.

Example:

```text
helpdesk.local  ->  192.168.1.50
```

Staff then open:

```text
http://helpdesk.local:8080
```

The ticketing app does not create DNS by itself. Super admin must set DNS in the router or local DNS server, then enter the same name in ticketing **Setup**.

### Option 1: IP address only, no DNS

Use this if you do not control router DNS.

1. On the server PC, open Command Prompt and run:

```bat
ipconfig
```

2. Note the IPv4 address, for example `192.168.1.50`.
3. Reserve that IP in the router DHCP settings so the server always gets the same IP.
4. Allow inbound TCP `8080` in Windows Firewall on the Private profile.
5. Login as super admin and open **Setup**.
6. Enter server IP, for example `192.168.1.50`.
7. Leave Custom DNS staff URL blank.
8. Save setup and scan the QR preview with a phone on the same Wi-Fi.
9. Open **Poster** and print it. QR opens `http://192.168.1.50:8080/`.

### Option 2: Friendly DNS name, recommended

1. Choose a local name, for example `helpdesk.local`.
2. Reserve fixed server IP in router DHCP, for example `192.168.1.50`.
3. Open router admin page. Look for one of these menus: **Local DNS**, **DNS Hosts**, **Static DNS**, **DNS Records**, **LAN DNS** or **DHCP/DNS**.
4. Add an A record:

```text
Name or Host: helpdesk.local
Type: A
IP address or Value: 192.168.1.50
TTL: 300 or default
```

Some routers only ask for host name. If the router already uses `company.local` as local domain, enter only `helpdesk` as host and the full name becomes `helpdesk.local`.

5. Make sure DHCP gives staff PCs and phones the router or local DNS server as their DNS server. If phones use public DNS like `8.8.8.8` only, local names will not resolve.
6. Reconnect phone Wi-Fi, or restart the phone network connection, so it gets fresh DNS settings.
7. Test from a staff PC:

```bat
ping helpdesk.local
nslookup helpdesk.local
```

Both should show the server IP, for example `192.168.1.50`.

8. Open in browser:

```text
http://helpdesk.local:8080
```

9. In ticketing **Setup**, enter server IP and set Custom DNS staff URL to:

```text
http://helpdesk.local:8080
```

10. Save setup, scan QR preview, then print **Poster**. QR will use the friendly DNS name.

### If router has no local DNS records

Use one of these:

- Windows Server DNS: create forward lookup zone `company.local`, then add A record `helpdesk` pointing to server IP. Point DHCP DNS to the Windows DNS server.
- Pi-hole: **Local DNS > DNS Records**, add `helpdesk.local` and server IP.
- AdGuard Home: **Filters > DNS rewrites**, add `helpdesk.local` and server IP.
- Firewall or MikroTik: add static DNS entry for `helpdesk.local` pointing to server IP, and make DHCP hand out the firewall as DNS.

### Hosts file fallback for a few Windows PCs

This works per PC only. Phones usually cannot use hosts files.

1. Open Notepad as Administrator.
2. Open `C:\Windows\System32\drivers\etc\hosts`.
3. Add this line, using your real server IP:

```text
192.168.1.50 helpdesk.local
```

4. Save, then test `ping helpdesk.local`.

### Troubleshooting DNS

- `ping helpdesk.local` says could not find host: DNS record missing, or device is not using local DNS.
- Ping shows wrong IP: old DNS record, hosts file entry, or server IP changed. Fix fixed IP reservation and DNS A record.
- Name resolves but page does not open: ticketing is stopped, firewall blocks TCP `8080`, phone is on guest Wi-Fi or mobile data, or branches are not routed to server LAN.
- IP link works but DNS link fails: app is fine, DNS setup is the problem. Use IP QR until DNS is fixed.
- DNS name works on PC but not phone: phone may use Private DNS, VPN, mobile data or public DNS. Turn off Private DNS for test, join office Wi-Fi, reconnect Wi-Fi.
- After changing DNS, run on Windows PC:

```bat
ipconfig /flushdns
```

### Removing :8080

DNS does not remove the port. `helpdesk.local` only resolves to the IP. The `:8080` part tells the browser which app port to use.

To use `http://helpdesk.local` without `:8080`, add a reverse proxy on port 80 or move the app to port 80 if free. Keep it LAN only and do not port-forward to the internet.


## HTTP transport warning

The app serves HTTP on the office LAN. Restrict TCP 8080 to trusted LAN or VPN clients only. Do not port-forward it to the internet. Use a VPN or HTTPS reverse proxy if traffic crosses untrusted network segments.
