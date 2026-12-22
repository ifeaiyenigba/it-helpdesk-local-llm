# Deployment, Update and Backup

## Recommended Docker layout
Permanent folder: `C:\ITTicketing`.
Important contents: app files, `docker-compose.yml`, `Dockerfile`, `data\ticketing.db`, `data\attachments`.
Clients use `http://SERVER-IP:8080`. Ollama has no host port; ticketing reaches it internally at `http://ollama:11434`.

## Start and stop
- Start or rebuild: `docker-update.bat` or `docker compose up -d --build --force-recreate`.
- Stop: `docker-stop.bat` or `docker compose down`.
- Never use `docker compose down -v` for normal updates. It deletes the Ollama model volume.

## Update
1. Download the new version zip.
2. Stop Docker.
3. Drag the zip onto `update-ticketing.bat` in the permanent folder.
4. Confirm the updater prints the new version.
5. Run `docker-update.bat`.
6. Open `/health` and confirm version and LLM ready.
7. Test one staff request and Smart Fill.

Every update must include a version change, README note and CHANGELOG entry.

## Backup
Back up the whole `data` folder together. It contains the database and attachments. Keep at least one copy off the server PC.
Test restore by stopping Docker, replacing `data` with the backup copy in a test folder, starting Docker and opening the dashboard.

## Move from Downloads to permanent folder
Stop Docker, copy the whole running folder including `data` to `C:\ITTicketing`, start Docker from the new folder, verify `/health`, then keep the old folder until tests pass.


## DNS name instead of IP
Recommended name: `helpdesk.local`, giving staff `http://helpdesk.local:8080`.
Best route: add a local DNS A record in the router, firewall, Windows DNS, Pi-hole or AdGuard Home pointing the name to the fixed server IP. Every client using that DNS server resolves it automatically.
Fallback for a few PCs: edit `C:\Windows\System32\drivers\etc\hosts` as Administrator and add `SERVER-IP helpdesk.local`. Phones usually cannot use hosts files, so router or local DNS is better.
Changing DNS does not remove the port. Removing `:8080` needs a reverse proxy on port 80 or moving the app to port 80.

## Exact rollout steps 1 to 8
1. Pull model: `docker exec it-ticketing-ollama ollama pull qwen2.5:0.5b`, then `docker exec it-ticketing-ollama ollama list`, then open `/health`.
2. Phone Smart Fill: open `http://SERVER-IP:8080`, choose a tile, type a complaint, press Smart Fill. Engine should say tiny local LLM.
3. Permanent folder: stop Docker, copy the whole running folder including `data` to `C:\ITTicketing`, start Docker there, verify health and tickets.
4. Fixed IP and firewall: reserve the server MAC address in router DHCP. In Windows Firewall allow inbound TCP 8080 on Private profile.
5. Accounts: login `admin` / `admin`, create named agents. Change admin password after rollout if policy requires stronger credentials.
6. Backup and restore: stop Docker, copy `data` to a dated backup. Restore into a test folder, start Docker, login and confirm tickets and attachments.
7. Poster and announcement: open `/poster`, print it, bookmark the staff link on shared PCs, send staff the link and ticket-code instruction.
8. Locations: from each branch open the staff link and submit a test ticket. If it fails, fix routing or VPN between branch and server network. Do not port-forward.
