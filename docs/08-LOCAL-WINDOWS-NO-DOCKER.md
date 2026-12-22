# Local Windows, No Docker

Use this route for the current rollout. Docker stays as a separate package only.

## Move from the Docker copy

1. Stop Docker so port 8080 is free: run `docker-stop.bat` in the old folder, or stop the ticketing container in Docker Desktop.
2. Unzip the Local Windows package into `C:\ITTicketing` so `start-ticketing.bat` sits directly inside that folder.
3. Copy your existing `data` folder from the Docker copy into `C:\ITTicketing\data`. That keeps tickets, accounts and attachments. Do not copy old Docker files into the new folder.
4. Make sure Windows Ollama is running. In PowerShell run `ollama list` and confirm `qwen2.5:0.5b` is listed. If it is missing, run `ollama pull qwen2.5:0.5b`.
5. Double-click `start-ticketing.bat` and keep that window open.
6. Open `http://localhost:8080/health`. Confirm version 1.0.3 and LLM ready.
7. Login at `http://localhost:8080/login` with username `admin` and password `admin`. Create named agent accounts.
8. Test Smart Fill from your phone at `http://SERVER-IP:8080`. The engine should say tiny local LLM, not offline rules.

## Network

- Reserve a fixed IP for the server PC in the router or DHCP server.
- Allow Python through Windows Firewall on Private networks, inbound TCP 8080.
- Staff link is `http://SERVER-IP:8080/`. Bookmark it on staff PCs.
- Optional DNS name: `helpdesk.local` pointing to the fixed server IP in router or local DNS. Staff then use `http://helpdesk.local:8080/`.
- Do not port-forward 8080 to the internet. Other branches need VPN or routed LAN.

## Daily operations

- Poster with QR code: open `/poster` using the exact staff link you want printed, confirm the QR scans to the staff page, then print it.
- Reports: IT login, then **Reports** for weekly, monthly, custom range and CSV export.
- Backup: the app backs up daily at 02:00 into `backups`, keeping the latest 14. You can also run `backup-ticketing.bat` any time. Copy backups off the server regularly.
- Health alerts: run `install-health-monitor.bat` once. It checks ticketing every 5 minutes and logs state changes to `health-alerts.log`.
- Start on boot: press `Win+R`, type `shell:startup`, and put a shortcut to `start-ticketing.bat` in that folder. Disable sleep on the server PC.
- Health check any time: run `check-health.bat`. It checks the local health endpoint and Windows Ollama, no Docker needed.
- Admin reset: run `reset-admin.bat`, restart `start-ticketing.bat`, then login with `admin` / `admin`.

## Go-live proof

- [ ] `/health` shows 1.0.3 and LLM ready.
- [ ] Phone Smart Fill uses tiny local LLM.
- [ ] System runs from `C:\ITTicketing`, not Downloads.
- [ ] Fixed IP, firewall and staff link confirmed.
- [ ] Agent accounts created.
- [ ] Backup taken and copied off the server.
- [ ] Poster QR scans to the right staff page.
- [ ] One test ticket from each location.
