# DNS, custom URL and first admin setup

Version 2.3.1.

## First login

Login with username `admin` and password `admin`. Admin is prompted to change password and complete setup before dashboard.

Setup lets admin set:

- New admin password
- Server IP address for phone QR code
- Optional custom DNS staff URL override
- Backup folder, default `D:\ITTicketingBackups` if drive D exists, otherwise local `backups`
- Optional first IT staff account

Admin creates IT staff in **IT staff**. IT staff are agents. Tickets can be assigned to any active agent or admin, and agents can claim unassigned tickets.

## Custom URL examples

- `http://helpdesk.local:8080`
- `http://ithelp.local:8080`
- `http://support.office.local:8080`

The app does not create DNS by itself. DNS must resolve the name to the server fixed IP.

## Best DNS setup

1. Reserve fixed IP for server PC in router DHCP, for example `192.168.1.50`.
2. In router, firewall, Windows DNS, Pi-hole or AdGuard Home, add local DNS A record:
   - Name: `helpdesk.local`
   - Type: `A`
   - Value: server fixed IP
3. Make sure staff PCs and phones use that DNS server, usually through DHCP.
4. Test from staff PC: `ping helpdesk.local`
5. Open `http://helpdesk.local:8080`
6. In ticketing **Setup**, set Custom staff URL to the same address.
7. Open `/poster` and print. QR will use custom URL.

## Hosts file fallback for few PCs

Edit `C:\Windows\System32\drivers\etc\hosts` as Administrator and add:

```text
192.168.1.50 helpdesk.local
```

Phones usually cannot use hosts files, so router or local DNS is better.

## Removing :8080

DNS does not remove the port. To use `http://helpdesk.local` without `:8080`, add a reverse proxy on port 80, or move app to port 80 if free and firewall allows it. Keep LAN only.

## Backup folder

Daily backup default:

- If drive D exists: `D:\ITTicketingBackups`
- Else: local `backups` folder

Admin can change it in **Setup** to any folder the server account can write to.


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
