#!/usr/bin/env python3
"""Local IT Ticketing System. Python standard library only, SQLite storage."""
import csv, ipaddress, socket, hashlib, hmac, html, io, json, os, re, secrets, shutil, smtplib, sqlite3, threading, time, urllib.error, urllib.request, uuid, zipfile
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

BASE = Path(__file__).resolve().parent
APP_VERSION = (BASE / "VERSION").read_text().strip() if (BASE / "VERSION").exists() else "dev"
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE)).expanduser()
DB_PATH = DATA_DIR / "ticketing.db"
ATTACH_DIR = DATA_DIR / "attachments"
def default_backup_dir():
    configured = os.environ.get("BACKUP_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    drive_d = Path("D:/")
    if drive_d.exists():
        return drive_d / "ITTicketingBackups"
    return BASE / "backups"
BACKUP_DIR = default_backup_dir()
HEALTH_STATE = {"llm_ok": None, "last_alert": None}
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
MAX_UPLOAD = 10 * 1024 * 1024
STATUSES = ["Open", "In Progress", "On Hold", "Resolved", "Closed"]
PRIORITIES = ["low", "medium", "high", "urgent"]
ROLES = ["requester", "agent", "admin", "super_admin"]
ADMIN_ROLES = ("admin", "super_admin")
IT_ROLES = ("agent", "admin", "super_admin")
SLA_HOURS = {"urgent": 1, "high": 4, "medium": 24, "low": 72}
QUICK_TEMPLATES = {
    "computer": ("Computer not working", "hardware", "high", "My computer is not working properly. Location and device details are below."),
    "printer": ("Printer problem", "hardware", "high", "The printer is not printing properly. Location and printer details are below."),
    "internet": ("Internet / Wi-Fi down", "network", "urgent", "Internet or Wi-Fi is down or very slow. Location details are below."),
    "email": ("Email / Microsoft 365", "access", "high", "I have an email or Microsoft 365 problem. I have not included my password."),
    "password": ("Password / login help", "access", "medium", "I need password or login help. I have not included my current password."),
    "software": ("App / software error", "software", "medium", "An app or software program is showing an error or not opening."),
    "access": ("Access request", "access", "medium", "I need access to a system, folder, app or shared resource."),
    "other": ("Something else", "other", "medium", "I need IT help with something else. Details are below."),
}
TILE_ART = {
    "computer": ("linear-gradient(135deg,#2563eb,#06b6d4)", "<rect x='8' y='10' width='48' height='32' rx='4'/><path d='M24 52h16M32 42v10'/>"),
    "printer": ("linear-gradient(135deg,#7c3aed,#ec4899)", "<path d='M18 24V10h28v14'/><rect x='10' y='24' width='44' height='22' rx='4'/><path d='M18 40h28v14H18z'/>"),
    "internet": ("linear-gradient(135deg,#059669,#84cc16)", "<path d='M10 26a34 34 0 0 1 44 0M18 36a22 22 0 0 1 28 0M26 45a11 11 0 0 1 12 0'/><circle cx='32' cy='54' r='3' fill='white'/>"),
    "email": ("linear-gradient(135deg,#ea580c,#f59e0b)", "<rect x='8' y='14' width='48' height='36' rx='5'/><path d='M10 18l22 17 22-17'/>"),
    "password": ("linear-gradient(135deg,#0891b2,#2563eb)", "<circle cx='24' cy='32' r='13'/><path d='M35 32h21M48 32v9M56 32v7'/>"),
    "software": ("linear-gradient(135deg,#4f46e5,#06b6d4)", "<rect x='10' y='10' width='44' height='44' rx='6'/><path d='M10 22h44M18 16h.1M26 16h.1M22 34l-6 6 6 6M42 34l6 6-6 6'/>"),
    "access": ("linear-gradient(135deg,#be123c,#f97316)", "<path d='M32 6l20 8v16c0 14-8 23-20 28C20 53 12 44 12 30V14z'/><path d='M23 32l6 6 12-13'/>"),
    "other": ("linear-gradient(135deg,#334155,#64748b)", "<circle cx='32' cy='32' r='24'/><path d='M24 24a8 8 0 1 1 11 7c-2 1-3 2-3 5'/><circle cx='32' cy='47' r='2' fill='white'/>"),
}
PUBLIC_TOKENS = {}
QUICK_HITS = {}
LOGIN_HITS = {}
TRACK_HITS = {}
SMART_HITS = {}
SMART_SEMAPHORE = threading.BoundedSemaphore(2)
SMART_CACHE = {}

def sla_due(priority, created=None):
    start = datetime.fromisoformat(created) if created else datetime.now(timezone.utc)
    return (start + timedelta(hours=SLA_HOURS.get(priority, 24))).isoformat(timespec="seconds")

def sla_label(ticket):
    if ticket["status"] in ("Resolved", "Closed"):
        return "Met" if not ticket["sla_due_at"] or (ticket["resolved_at"] or "") <= ticket["sla_due_at"] else "Breached"
    if not ticket["sla_due_at"]:
        return "No SLA"
    due = datetime.fromisoformat(ticket["sla_due_at"])
    left = (due - datetime.now(timezone.utc)).total_seconds() / 3600
    if left < 0:
        return f"Breached {abs(left):.1f}h ago"
    if left <= 2:
        return f"At risk, {left:.1f}h left"
    return f"{left:.0f}h left"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def esc(v):
    return html.escape("" if v is None else str(v), quote=True)

def smart_fill_rules(text):
    t = text.lower()
    rules = [
        (("pos", "till", "checkout", "barcode", "scanner"), "Device not working", "hardware"),
        (("printer", "printing", "receipt"), "Printer not printing", "hardware"),
        (("internet", "wifi", "wi-fi", "network", "router", "offline"), "Internet / network problem", "network"),
        (("password", "locked out", "reset"), "Password reset request", "access"),
        (("outlook", "teams", "microsoft 365", "office 365", "email", "m365"), "Microsoft 365 / email problem", "access"),
        (("slow", "hanging", "freezing", "frozen"), "Computer slow or freezing", "hardware"),
        (("app", "software", "error", "crash", "not opening"), "Software error", "software"),
        (("screen off", "black screen", "blank screen", "no display", "screen not"), "Laptop screen not displaying", "hardware"),
        (("screen", "keyboard", "mouse", "monitor", "laptop", "computer", "pc"), "Hardware problem", "hardware"),
    ]
    title, category = "IT support request", "other"
    for words, candidate, cat in rules:
        if any(w in t for w in words):
            title, category = candidate, cat
            break
    if any(w in t for w in ("work stopped", "cannot work", "office down", "everyone affected", "urgent", "customers waiting")):
        priority = "urgent"
    elif any(w in t for w in ("can't work", "not working", "down", "login", "printer", "screen off", "black screen", "blank screen", "no display")):
        priority = "high"
    elif any(w in t for w in ("slow", "sometimes", "request", "install", "new staff")):
        priority = "medium"
    else:
        priority = "medium"
    branch = ""
    for name in ():
        if name.lower() in t:
            branch = name
            break
    device_match = re.search(r"\b(reception pc|office pc|laptop|desktop|printer)\b", t)
    clean = text.strip().rstrip(".")
    description = f"I need help with this: {clean}. Please help me confirm what is causing it, whether I can keep working, and what workaround I should use meanwhile."
    if title == "Laptop screen not displaying":
        description = "My laptop screen is off or not displaying, so I cannot work properly. Please help me check the power, charger, brightness, sleep or display output settings, and whether an external monitor works."
    checks = {
        "hardware": "I can check power, cables and charger, try one restart, and note any lights, sounds or error messages.",
        "network": "I can check my Wi-Fi or cable connection and whether other devices around me are affected.",
        "access": "I can confirm my exact account and error message. I will not share my password in the ticket.",
        "software": "I can note the app name, exact error and what I was doing when it happened.",
        "other": "I can note when it started, who else is affected and what changed just before it happened.",
    }[category]
    return {"title": title, "description": description, "category": category, "priority": priority,
            "branch": branch, "device": device_match.group(1).title() if device_match else "",
            "suggested_checks": checks, "engine": "offline rules"}

def smart_fill(text):
    started = time.time()
    cache_key = re.sub(r"\s+", " ", text.strip().lower())
    if cache_key in SMART_CACHE:
        cached = dict(SMART_CACHE[cache_key]); cached["engine"] += " (cached)"; cached["elapsed_ms"] = 0; return cached
    fallback = smart_fill_rules(text)
    model = os.environ.get("OLLAMA_MODEL", "").strip()
    if not model:
        fallback["elapsed_ms"] = round((time.time() - started) * 1000); return fallback
    prompt = f"""You are the intake assistant for a workplace IT help desk.
Convert a short staff complaint into a clear, useful support ticket. Return JSON only, no markdown.
Keys: title, description, category, priority, branch, device, suggested_checks.
Rules:
- title: short and specific, maximum 8 words. Do not copy a vague complaint word for word.
- description: 2 short sentences in FIRST PERSON as the staff member writing the request. Use I, my and me. Never use third person such as the user, staff reported, or they. Expand abbreviations and state my problem and impact. Do not invent location, device model, error codes or actions already taken.
- category: one of hardware, software, network, access, other.
- priority: low, medium, high or urgent. High if the person cannot work. Urgent only if a whole team or site is stopped.
- branch: location or department only if mentioned, otherwise empty.
- device: device type or name only if mentioned, otherwise empty.
- suggested_checks: one short first-person sentence starting with I can, with safe first checks I can do.
Example complaint: laptop screen off
Example JSON: {{"title":"Laptop screen not displaying","description":"My laptop screen is off or blank, so I cannot work properly. Please help me check the charger, brightness and display settings.","category":"hardware","priority":"high","branch":"","device":"Laptop","suggested_checks":"I can check my charger, power light and brightness, then test an external monitor if available."}}
Complaint: {text}"""
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json", "keep_alive": "30m",
                          "options": {"temperature": 0, "num_predict": 170, "num_ctx": 1024}}).encode()
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/generate"
    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        parsed = json.loads(data.get("response", "{}"))
        result = dict(fallback)
        for key in ("title", "description", "branch", "device", "suggested_checks"):
            if isinstance(parsed.get(key), str) and parsed[key].strip():
                result[key] = parsed[key].strip()[:1000]
        if parsed.get("category") in ("hardware", "software", "network", "access", "other"):
            result["category"] = parsed["category"]
        if parsed.get("priority") in PRIORITIES:
            result["priority"] = parsed["priority"]
        result["engine"] = f"tiny local LLM ({model})"
        result["elapsed_ms"] = round((time.time() - started) * 1000)
        if len(SMART_CACHE) > 200: SMART_CACHE.clear()
        SMART_CACHE[cache_key] = dict(result)
        return result
    except Exception as e:
        fallback = dict(fallback)
        detail = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
        fallback["engine"] = f"offline rules (LLM unavailable: {detail})"
        fallback["elapsed_ms"] = round((time.time() - started) * 1000)
        print(f"Smart Fill LLM fallback: {e}")
        return fallback


def warm_llm():
    model = os.environ.get("OLLAMA_MODEL", "").strip()
    if not model:
        return
    for attempt in range(1, 21):
        try:
            status = llm_status()
            if not status["ok"] and "not found" in status["message"]:
                print(f"Downloading Smart Fill model {model} into Ollama...")
                pull_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/pull"
                pull_req = urllib.request.Request(pull_url, data=json.dumps({"model": model, "stream": False}).encode(), headers={"Content-Type": "application/json"})
                urllib.request.urlopen(pull_req, timeout=1800).read()
                print(f"Smart Fill model downloaded: {model}")
            payload = json.dumps({"model": model, "prompt": "Reply OK", "stream": False, "keep_alive": "30m",
                                  "options": {"temperature": 0, "num_predict": 2, "num_ctx": 512}}).encode()
            url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/generate"
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=90).read()
            print(f"Smart Fill LLM warmed: {model}")
            return
        except Exception as e:
            if attempt == 1:
                print(f"Smart Fill LLM warmup waiting for Ollama: {e}")
            time.sleep(15)
    print("Smart Fill LLM warmup skipped after retries; offline rules remain available")

def llm_status():
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b").strip()
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(url + "/api/tags", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode())
        models = [m.get("name", "") for m in data.get("models", [])]
        return {"ok": model in models, "model": model, "url": url, "models": models,
                "message": "LLM ready" if model in models else f"Model {model} not found in Ollama"}
    except Exception as e:
        return {"ok": False, "model": model, "url": url, "models": [], "message": f"Ollama unreachable: {type(e).__name__}: {e}"}

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240000).hex()
    return f"pbkdf2_sha256${salt}${digest}"

def check_password(password, stored):
    try:
        _, salt, _ = stored.split("$", 2)
        return hmac.compare_digest(hash_password(password, salt), stored)
    except Exception:
        return False

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    legacy_db = BASE / "ticketing.db"
    if DATA_DIR.resolve() != BASE.resolve():
        if legacy_db.exists() and not DB_PATH.exists():
            shutil.copy2(legacy_db, DB_PATH)
        legacy_attachments = BASE / "attachments"
        if legacy_attachments.exists():
            ATTACH_DIR.mkdir(parents=True, exist_ok=True)
            for src in legacy_attachments.rglob("*"):
                if src.is_file():
                    dst = ATTACH_DIR / src.relative_to(legacy_attachments)
                    if not dst.exists():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
    ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT UNIQUE, email TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('requester','agent','admin','super_admin')),
          is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS tickets(
          id INTEGER PRIMARY KEY, ticket_code TEXT UNIQUE, title TEXT NOT NULL, description TEXT NOT NULL,
          category TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open',
          requester_id INTEGER NOT NULL REFERENCES users(id), agent_id INTEGER REFERENCES users(id),
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL, resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS comments(
          id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
          user_id INTEGER NOT NULL REFERENCES users(id), message TEXT NOT NULL,
          is_internal INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS attachments(
          id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
          uploaded_by INTEGER NOT NULL REFERENCES users(id), filename TEXT NOT NULL,
          stored_name TEXT NOT NULL, content_type TEXT, size INTEGER NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
          token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
          csrf TEXT NOT NULL, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS kb_articles(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, category TEXT,
          created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS canned_responses(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY, ticket_id INTEGER REFERENCES tickets(id), recipient TEXT NOT NULL,
          subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL);
        """)
        users_sql = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()[0]
        if "super_admin" not in users_sql:
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("PRAGMA legacy_alter_table=ON")
            con.execute("ALTER TABLE users RENAME TO users_old")
            con.execute("""CREATE TABLE users(
              id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT UNIQUE, email TEXT NOT NULL UNIQUE,
              password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('requester','agent','admin','super_admin')),
              is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, must_change_password INTEGER NOT NULL DEFAULT 0)""")
            old_cols = {r[1] for r in con.execute("PRAGMA table_info(users_old)")}
            must = "must_change_password" if "must_change_password" in old_cols else "0"
            con.execute(f"INSERT INTO users(id,name,username,email,password_hash,role,is_active,created_at,must_change_password) SELECT id,name,username,email,password_hash,role,is_active,created_at,{must} FROM users_old")
            con.execute("DROP TABLE users_old")
            con.execute("PRAGMA legacy_alter_table=OFF")
            con.execute("PRAGMA foreign_keys=ON")

        broken_tables = con.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND sql LIKE '%users_old%'").fetchall()
        if broken_tables:
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("PRAGMA legacy_alter_table=ON")
            for table_name, table_sql in broken_tables:
                temp_name = table_name + "_repair_old"
                con.execute(f"DROP TABLE IF EXISTS {temp_name}")
                con.execute(f"ALTER TABLE {table_name} RENAME TO {temp_name}")
                con.execute(table_sql.replace("users_old", "users"))
                new_cols = [r[1] for r in con.execute(f"PRAGMA table_info({table_name})")]
                old_cols = {r[1] for r in con.execute(f"PRAGMA table_info({temp_name})")}
                common = [c for c in new_cols if c in old_cols]
                cols_sql = ",".join(common)
                con.execute(f"INSERT INTO {table_name}({cols_sql}) SELECT {cols_sql} FROM {temp_name}")
                con.execute(f"DROP TABLE {temp_name}")
            con.execute("PRAGMA legacy_alter_table=OFF")
            con.execute("PRAGMA foreign_keys=ON")
        user_cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        if "must_change_password" not in user_cols:
            con.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
        if "username" not in user_cols:
            con.execute("ALTER TABLE users ADD COLUMN username TEXT")
            con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username)")
        cols = {r[1] for r in con.execute("PRAGMA table_info(tickets)")}
        for col, ddl in {
            "branch": "TEXT", "device": "TEXT", "contact_phone": "TEXT", "source": "TEXT DEFAULT 'web'",
            "sla_due_at": "TEXT", "first_response_at": "TEXT", "satisfaction_rating": "INTEGER",
            "satisfaction_comment": "TEXT", "requester_contact": "TEXT"}.items():
            if col not in cols:
                con.execute(f"ALTER TABLE tickets ADD COLUMN {col} {ddl}")
        for name in ["hardware", "software", "network", "access", "other"]:
            con.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (name,))
        if not con.execute("SELECT id FROM kb_articles LIMIT 1").fetchone():
            articles = [
                ("Printer not printing", "hardware", "Check paper, power and cable. Try printing from another computer. Note the exact error and printer location, then submit a Quick Request."),
                ("Computer frozen", "hardware", "Save your work if possible. Note the device name and exact error. Restart once, then submit a Quick Request if it returns."),
                ("Internet down", "network", "Check router power and lights. Note which devices are affected and when it started. Submit an urgent Quick Request."),
                ("Microsoft 365 login problem", "access", "Check caps lock and confirm the email address. Never send your password in a ticket. Screenshot the exact error if possible."),
            ]
            for title, cat, body in articles:
                con.execute("INSERT INTO kb_articles(title,body,category,created_at,updated_at) VALUES(?,?,?,?,?)", (title, body, cat, now(), now()))
        if not con.execute("SELECT id FROM canned_responses LIMIT 1").fetchone():
            for title, body in [
                ("We are checking", "Thanks for reporting this. IT is checking now and will update you here shortly."),
                ("Please restart and confirm", "Please restart the device once, then reply here to confirm whether the issue is cleared."),
                ("Need exact error", "Please reply with your location, device name, and the exact error message or a screenshot."),
                ("Resolved, please confirm", "This should now be fixed. Please test and reply here to confirm, or reopen by commenting if it returns."),
            ]:
                con.execute("INSERT INTO canned_responses(title,body,created_at) VALUES(?,?,?)", (title, body, now()))
        for t in con.execute("SELECT id,priority,created_at FROM tickets WHERE sla_due_at IS NULL").fetchall():
            con.execute("UPDATE tickets SET sla_due_at=? WHERE id=?", (sla_due(t["priority"], t["created_at"]), t["id"]))
        for t in con.execute("SELECT id,ticket_code FROM tickets WHERE ticket_code IS NULL OR ticket_code NOT LIKE 'TKT-%-%'").fetchall():
            con.execute("UPDATE tickets SET ticket_code=? WHERE id=?", (f"TKT-{t['id']:06d}-{secrets.token_hex(3).upper()}", t["id"]))
        admin_username = os.environ.get("ADMIN_USERNAME", "admin").strip().lower()
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@company.local").lower()
        admin_password = os.environ.get("ADMIN_PASSWORD", "admin")
        marker = DATA_DIR / ".admin-credentials-v1.9"
        reset_marker = DATA_DIR / ".reset-admin-requested"
        initialized = con.execute("SELECT value FROM settings WHERE key='admin_initialized'").fetchone()
        admin = con.execute("SELECT * FROM users WHERE username=? OR email=?", (admin_username, admin_email)).fetchone()
        if not admin:
            con.execute("INSERT INTO users(name,username,email,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                        ("Administrator", admin_username, admin_email, hash_password(admin_password), "admin", now()))
            con.execute("UPDATE users SET role='super_admin',must_change_password=1 WHERE username=?", (admin_username,))
            marker.write_text("admin credentials initialised\n")
            con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('admin_initialized','1')")
        elif admin["username"] == admin_username and admin["role"] != "super_admin":
            con.execute("UPDATE users SET role='super_admin' WHERE id=?", (admin["id"],))
        if admin and reset_marker.exists():
            con.execute("UPDATE users SET username=?, password_hash=?, role='super_admin', is_active=1, must_change_password=1 WHERE id=?",
                        (admin_username, hash_password(admin_password), admin["id"]))
            con.execute("DELETE FROM sessions WHERE user_id=?", (admin["id"],))
            marker.write_text("admin credentials reset by explicit request\n")
            con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('admin_initialized','1')")
            reset_marker.unlink(missing_ok=True)
        elif admin and not initialized:
            con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('admin_initialized','1')")
            marker.write_text("admin credentials initialised\n")

def is_super(user): return user["role"] == "super_admin"
def is_admin(user): return user["role"] in ADMIN_ROLES
def can_manage_account(actor, target_role):
    if actor["role"] == "super_admin": return True
    if actor["role"] == "admin": return target_role in ("agent", "requester")
    return False

def get_setting(key, default=""):
    try:
        with db() as con:
            row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
    except Exception:
        return default

def set_setting(key, value):
    with db() as con:
        con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

def effective_backup_dir():
    configured = get_setting("backup_dir", "").strip()
    return Path(configured).expanduser() if configured else BACKUP_DIR

def detected_server_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]; sock.close()
        return ip
    except Exception:
        return ""

def public_base_url(host=None):
    configured = get_setting("public_base_url", os.environ.get("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    if configured:
        return configured + "/"
    server_ip = get_setting("server_ip", os.environ.get("SERVER_IP", "")).strip()
    if server_ip:
        return f"http://{server_ip}:{PORT}/"
    return f"http://{host or f'localhost:{PORT}'}/"

def qr_svg(url):
    try:
        import segno
        out = io.BytesIO()
        segno.make(url, error="m").save(out, kind="svg", scale=9, border=2, dark="#12355b")
        svg = out.getvalue().decode()
        return svg[svg.find("<svg"):]
    except Exception:
        return "<p><b>QR code unavailable in this install. Use the link below.</b></p>"

def create_backup(reason="scheduled"):
    backup_dir = effective_backup_dir()
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"ticketing-data-{stamp}.zip"
    snapshot = backup_dir / f".snapshot-{stamp}.db"
    if DB_PATH.exists():
        src = sqlite3.connect(DB_PATH); dst = sqlite3.connect(snapshot)
        try:
            src.backup(dst)
            check = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok": raise RuntimeError(f"Backup integrity check failed: {check}")
        finally:
            dst.close(); src.close()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        if snapshot.exists(): z.write(snapshot, "data/ticketing.db")
        marker = DATA_DIR / ".admin-credentials-v1.9"
        if marker.exists(): z.write(marker, "data/.admin-credentials-v1.9")
        if ATTACH_DIR.exists():
            for f in ATTACH_DIR.rglob("*"):
                if f.is_file(): z.write(f, "data/attachments/" + str(f.relative_to(ATTACH_DIR)))
        z.writestr("backup-info.txt", f"Created {now()} UTC\nReason: {reason}\nVersion: {APP_VERSION}\n")
    snapshot.unlink(missing_ok=True)
    backups = sorted(backup_dir.glob("ticketing-data-*.zip"), key=lambda x: x.stat().st_mtime, reverse=True)
    for old in backups[int(os.environ.get("BACKUP_RETENTION", "14")):]:
        old.unlink(missing_ok=True)
    print(f"Backup created: {target}")
    return target

def backup_scheduler():
    while True:
        target_time = os.environ.get("BACKUP_TIME", "02:00")
        try:
            hour, minute = [int(x) for x in target_time.split(":")]
        except Exception:
            hour, minute = 2, 0
        now_local = datetime.now()
        run_at = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if run_at <= now_local: run_at += timedelta(days=1)
        time.sleep(max(1, (run_at - now_local).total_seconds()))
        try: create_backup("scheduled daily")
        except Exception as e: print(f"Scheduled backup failed: {e}")

def send_health_alert(subject, body):
    recipient = os.environ.get("HEALTH_ALERT_EMAIL", os.environ.get("ADMIN_ALERT_EMAIL", "")).strip()
    with db() as con:
        cur = con.execute("INSERT INTO notifications(ticket_id,recipient,subject,body,status,created_at) VALUES(NULL,?,?,?,'queued',?)",
                          (recipient or "health-alert-not-configured", subject, body, now()))
        nid = cur.lastrowid
    if recipient:
        threading.Thread(target=send_notification, args=(nid,), daemon=True).start()
    webhook = os.environ.get("HEALTH_ALERT_WEBHOOK", "").strip()
    if webhook:
        try:
            req = urllib.request.Request(webhook, data=json.dumps({"subject": subject, "body": body, "version": APP_VERSION}).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:
            print(f"Health alert webhook failed: {e}")
    print(f"HEALTH ALERT: {subject} - {body}")

def health_monitor():
    interval = max(30, int(os.environ.get("HEALTH_CHECK_SECONDS", "60")))
    while True:
        status = llm_status()
        ok = bool(status["ok"])
        previous = HEALTH_STATE["llm_ok"]
        if previous is not None and ok != previous:
            if ok:
                send_health_alert("IT Help Desk LLM recovered", f"Ollama model {status['model']} is ready again.")
            else:
                send_health_alert("IT Help Desk LLM down", f"Ollama is unavailable. {status['message']}. Smart Fill is using offline rules.")
            HEALTH_STATE["last_alert"] = now()
        HEALTH_STATE["llm_ok"] = ok
        time.sleep(interval)

def notify(ticket, event):
    with db() as con:
        req = con.execute("SELECT name,email FROM users WHERE id=?", (ticket["requester_id"],)).fetchone()
        contact = ticket["requester_contact"] if "requester_contact" in ticket.keys() else None
        if contact and "@" in contact:
            req = {"name": req["name"], "email": contact}
        if not req:
            return
        subject = f"[{ticket['ticket_code']}] {event}: {ticket['title']}"
        body = (f"Hello {req['name']},\n\nTicket {ticket['ticket_code']} update: {event}.\n"
                f"Status: {ticket['status']}\nPriority: {ticket['priority']}\nCategory: {ticket['category']}\n")
        cur = con.execute("INSERT INTO notifications(ticket_id,recipient,subject,body,status,created_at) VALUES(?,?,?,?,?,?)",
                          (ticket["id"], req["email"], subject, body, "queued", now()))
        nid = cur.lastrowid
    threading.Thread(target=send_notification, args=(nid,), daemon=True).start()

def send_notification(nid):
    host = os.environ.get("SMTP_HOST")
    if not host:
        with db() as con:
            con.execute("UPDATE notifications SET status='queued',detail='SMTP not configured' WHERE id=?", (nid,))
        return
    with db() as con:
        n = con.execute("SELECT * FROM notifications WHERE id=?", (nid,)).fetchone()
    try:
        msg = EmailMessage()
        msg["From"] = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USER", "helpdesk@localhost"))
        msg["To"] = n["recipient"]; msg["Subject"] = n["subject"]; msg.set_content(n["body"])
        port = int(os.environ.get("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            if os.environ.get("SMTP_TLS", "1") == "1":
                smtp.starttls()
            if os.environ.get("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
        status, detail = "sent", ""
    except Exception as e:
        status, detail = "failed", str(e)[:300]
    with db() as con:
        con.execute("UPDATE notifications SET status=?,detail=? WHERE id=?", (status, detail, nid))

def parse_multipart(body, content_type):
    fields, files = {}, []
    m = re.search(r"boundary=(.+)", content_type)
    if not m:
        return fields, files
    boundary = m.group(1).strip().strip('"').encode()
    for part in body.split(b"--" + boundary):
        if not part or part in (b"--", b"--\r\n"):
            continue
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        if part.endswith(b"--"):
            part = part[:-2].rstrip(b"\r\n")
        head, sep, data = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = head.decode(errors="ignore")
        name_m = re.search(r'name="([^"]+)"', headers)
        if not name_m:
            continue
        name = name_m.group(1)
        file_m = re.search(r'filename="([^"]*)"', headers)
        if file_m and file_m.group(1):
            type_m = re.search(r"Content-Type:\s*([^\r\n]+)", headers, re.I)
            files.append({"field": name, "filename": Path(file_m.group(1)).name,
                          "content_type": type_m.group(1).strip() if type_m else "application/octet-stream",
                          "data": data})
        else:
            fields[name] = data.decode(errors="ignore")
    return fields, files

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;background:#f4f6f8;color:#17202a}
header{position:sticky;top:0;z-index:30;background:#12355bee;backdrop-filter:blur(10px);color:#fff;padding:12px 22px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;box-shadow:0 8px 24px #0002}
header a{color:#fff;text-decoration:none;padding:8px 11px;border-radius:999px}header a:hover{background:#ffffff22}header a.active{background:#fff;color:#12355b;font-weight:800}header b{font-size:19px}.brand{padding:0!important}.crumbs{color:#5b6b7a;margin:0 0 14px}.crumbs a{color:#1769aa;text-decoration:none;font-weight:700}footer{max-width:1180px;margin:28px auto;padding:18px 16px;color:#5b6b7a;display:flex;gap:14px;flex-wrap:wrap}footer a{color:#1769aa;text-decoration:none;font-weight:700}@media(max-width:760px){header{padding:10px 12px;gap:6px}header a{padding:7px 9px;font-size:14px}}.sp{flex:1}main{max-width:1180px;margin:24px auto;padding:0 16px}
.card{background:#fff;border:1px solid #dbe2ea;border-radius:12px;padding:18px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.metric{font-size:30px;font-weight:700}
label{display:block;margin:10px 0 5px;font-weight:600}input,select,textarea{width:100%;padding:10px;border:1px solid #b8c4d0;border-radius:8px;background:#fff}
textarea{min-height:110px}button,.btn{display:inline-block;background:#1769aa;color:#fff;border:0;padding:10px 15px;border-radius:8px;cursor:pointer;text-decoration:none}
button.secondary,.btn.secondary{background:#5b6b7a}button.danger{background:#b42318}table{width:100%;border-collapse:collapse;background:#fff}
th,td{padding:10px;border-bottom:1px solid #e3e8ee;text-align:left;vertical-align:top}.badge{display:inline-block;padding:3px 8px;border-radius:999px;background:#e8eef5}
.urgent{background:#fee4e2}.high{background:#fef0c7}.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;align-items:end}
.comment{border-left:4px solid #1769aa;padding:8px 12px;margin:10px 0;background:#f8fafc}.internal{border-color:#b54708;background:#fffaf0}
.small{color:#5b6b7a;font-size:13px}.error{background:#fee4e2;color:#7a271a;padding:12px;border-radius:8px;border:1px solid #fda29b}.ok{background:#dcfae6;color:#05603a;padding:12px;border-radius:8px;border:1px solid #75e0a7}
.inline{display:inline}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.hero{position:relative;overflow:hidden;border-radius:22px;padding:30px;color:#fff;background:linear-gradient(120deg,#0f2f5f,#2563eb 55%,#06b6d4);box-shadow:0 18px 40px #2563eb33;margin-bottom:18px}
.hero h1{font-size:clamp(30px,5vw,52px);line-height:1.02;margin:8px 0}.hero p{font-size:18px;max-width:650px}.hero-art{position:absolute;right:-20px;bottom:-35px;width:min(430px,55vw);opacity:.95}
.steps{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}.step{background:#ffffff24;border:1px solid #ffffff55;border-radius:999px;padding:8px 13px;font-weight:700}
.tile-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:14px}.tile{display:block;color:#17202a;text-decoration:none;background:#fff;border:2px solid transparent;border-radius:18px;padding:16px;box-shadow:0 8px 24px #17202a14;transition:.15s}.tile:hover{transform:translateY(-3px);box-shadow:0 14px 30px #17202a22}.tile.selected{border-color:#2563eb}
.tile-art{height:118px;border-radius:14px;display:grid;place-items:center;margin-bottom:12px}.tile-art svg{width:76px;height:76px;fill:none;stroke:#fff;stroke-width:4;stroke-linecap:round;stroke-linejoin:round}.tile b{font-size:18px}.tile span{display:block;color:#5b6b7a;margin-top:4px}
.quick-form{border-top:6px solid #2563eb}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:0 14px}.big-send{width:100%;font-size:19px;font-weight:800;padding:16px;border-radius:12px;background:linear-gradient(90deg,#2563eb,#06b6d4)}
details{margin:14px 0;background:#f8fafc;border:1px solid #dbe2ea;border-radius:12px;padding:12px}summary{cursor:pointer;font-weight:700}
@media(max-width:650px){.hero{padding:22px}.hero-art{opacity:.28}.tile-grid{grid-template-columns:1fr 1fr}.tile-art{height:92px}}
body.dark{background:#0f172a;color:#e2e8f0}body.dark .card,body.dark table,body.dark .tile{background:#1e293b;color:#e2e8f0;border-color:#334155}
body.dark input,body.dark select,body.dark textarea{background:#0f172a;color:#e2e8f0;border-color:#475569}body.dark .small,body.dark .tile span{color:#94a3b8}
body.dark th,body.dark td{border-color:#334155}body.dark details{background:#0f172a;border-color:#334155}
body.dark .error{background:#450a0a;color:#fecaca;border-color:#b91c1c}body.dark .ok{background:#052e16;color:#bbf7d0;border-color:#15803d}
body.dark a{color:#93c5fd}body.dark .badge{background:#334155;color:#e2e8f0}body.dark .comment{background:#0f172a;color:#e2e8f0;border-color:#334155}body.dark .comment.internal{background:#451a03;color:#fde68a;border-color:#b45309}
body.dark input::placeholder,body.dark textarea::placeholder{color:#94a3b8;opacity:1}body.dark input:-webkit-autofill{-webkit-text-fill-color:#e2e8f0;box-shadow:0 0 0 1000px #0f172a inset}
body.dark button.secondary{background:#334155;color:#f8fafc}body.dark .crumbs,body.dark footer{color:#cbd5e1}
.fade-in{animation:fade .25s ease}@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
#toast{position:fixed;right:18px;bottom:18px;background:#0f2f5f;color:#fff;padding:13px 16px;border-radius:12px;box-shadow:0 14px 35px #0004;display:none;z-index:20}
.live-dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#22c55e;margin-right:6px;animation:pulse 1.6s infinite}@keyframes pulse{50%{opacity:.35}}
"""


JS = """
<script>
function toast(msg){let t=document.getElementById('toast');if(!t)return;t.textContent=msg;t.style.display='block';setTimeout(()=>t.style.display='none',4200)}
function toggleTheme(){document.body.classList.toggle('dark');localStorage.setItem('ticket-theme',document.body.classList.contains('dark')?'dark':'light')}
if(localStorage.getItem('ticket-theme')==='dark')document.addEventListener('DOMContentLoaded',()=>document.body.classList.add('dark'));
document.addEventListener('DOMContentLoaded',()=>{
  document.querySelectorAll('.tile[data-title]').forEach(tile=>tile.addEventListener('click',e=>{
    e.preventDefault();
    document.querySelectorAll('.tile').forEach(x=>x.classList.remove('selected'));tile.classList.add('selected');
    const form=document.getElementById('send');if(!form)return;
    form.style.display='block';form.classList.add('fade-in');
    document.getElementById('quick-title').value=tile.dataset.title;
    document.getElementById('quick-category').value=tile.dataset.category;
    document.getElementById('quick-priority').value=tile.dataset.priority;
    document.getElementById('quick-description').value=tile.dataset.description;
    document.getElementById('quick-heading').textContent='Almost done: '+tile.dataset.title;
    form.scrollIntoView({behavior:'smooth',block:'center'});
    setTimeout(()=>document.getElementById('quick-name').focus(),350);
  }));
  const smart=document.getElementById('smart-form');
  if(smart)smart.addEventListener('submit',async e=>{
    e.preventDefault();const text=document.getElementById('smart-text').value.trim();if(!text)return;
    const btn=document.getElementById('smart-btn');btn.disabled=true;btn.textContent='Thinking locally...';
    try{
      const r=await fetch('/api/smart-fill',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'text='+encodeURIComponent(text)});const d=await r.json();
      const form=document.getElementById('send');form.style.display='block';form.classList.add('fade-in');
      document.getElementById('quick-title').value=d.title;document.getElementById('quick-category').value=d.category;
      document.getElementById('quick-priority').value=d.priority;document.getElementById('quick-description').value=d.description;
      document.getElementById('quick-heading').textContent='Almost done: '+d.title;
      if(d.branch)document.getElementById('quick-branch').value=d.branch;
      if(d.device)document.getElementById('quick-device').value=d.device;
      const checks=document.getElementById('smart-checks');if(d.suggested_checks){checks.textContent='Suggested first checks: '+d.suggested_checks;checks.style.display='block';}
      toast('Smart Fill done with '+d.engine+'. Check and send.');
      form.scrollIntoView({behavior:'smooth',block:'center'});
    }catch(err){toast('Smart Fill could not run. Pick a picture tile instead.')}
    btn.disabled=false;btn.textContent='Smart fill';
  });
  const search=document.querySelector('input[name="search"]'),status=document.querySelector('select[name="status"]');
  function liveFilter(){
    const q=(search?search.value:'').toLowerCase(),st=status?status.value:'';
    document.querySelectorAll('#ticket-table tbody tr[data-search]').forEach(row=>{
      row.style.display=(!q||row.dataset.search.includes(q))&&(!st||row.dataset.status===st)?'':'none';
    });
  }
  if(search)search.addEventListener('input',liveFilter);if(status)status.addEventListener('change',liveFilter);
  if(document.getElementById('ticket-table')||document.getElementById('ticket-detail')){
    let known=document.querySelector('main').innerHTML;
    setInterval(async()=>{
      if(document.hidden)return;
      try{
        const r=await fetch(location.href,{headers:{'X-Requested-With':'fetch'}});const html=await r.text();
        const doc=new DOMParser().parseFromString(html,'text/html');const fresh=doc.querySelector('main').innerHTML;
        if(fresh!==known){known=fresh;toast('New ticket update available. Refresh when ready.');const b=document.getElementById('refresh-note');if(b)b.style.display='inline-block';}
      }catch(e){}
    },30000);
  }
});
</script>
"""

class Handler(BaseHTTPRequestHandler):
    server_version = "ITTicketing/1.0"
    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args))
    def send_html(self, body, status=200, headers=None):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    def send_json(self, data, status=200):
        body=json.dumps(data).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def redirect(self, path, headers=None):
        h = {"Location": path}; h.update(headers or {})
        self.send_html("", 303, h)
    def layout(self, title, content, user=None):
        current = urlparse(self.path).path if hasattr(self, "path") else "/"
        def link(url, label):
            active = " active" if current == url or (url != "/" and current.startswith(url + "/")) else ""
            return f'<a class="nav-link{active}" href="{url}">{esc(label)}</a>'
        if user:
            links = [("/", "Dashboard"), ("/quick", "Staff request"), ("/tickets/new", "New ticket"), ("/kb", "Help articles"), ("/reports", "Reports"), ("/poster", "Poster")]
            if user["role"] in ADMIN_ROLES:
                if user["role"] == "super_admin": links += [("/admin/setup", "Setup")]
                links += [("/admin/users", "IT staff"), ("/admin/categories", "Categories"), ("/admin/kb", "Manage help"), ("/admin/notifications", "Email log")]
            links += [("/account/password", "Password")]
            nav = "<span class='sp'></span>" + "".join(link(u, t) for u, t in links)
            nav += f'<span>{esc(user["name"])} ({esc(user["role"])})</span>'
            nav += f'<form class="inline" method="post" action="/logout"><input type="hidden" name="csrf" value="{esc(user["csrf"])}"><button class="secondary" type="submit">Logout</button></form>'
            footer = "<footer><a href='/'>Dashboard</a><a href='/quick'>Staff request</a><a href='/track'>Track request</a><a href='/kb'>Help articles</a><span>IT Ticketing System</span></footer>"
        else:
            nav = "<span class='sp'></span>" + link("/", "Send request") + link("/track", "Track request") + link("/kb", "Help articles") + link("/login", "IT staff")
            footer = "<footer><a href='/'>Send request</a><a href='/track'>Track request</a><a href='/kb'>Help articles</a><a href='/login'>IT staff login</a><span>No account needed for staff requests.</span></footer>"
        return f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{esc(title)}</title><style>{CSS}</style></head><body><header><a class='brand' href='/'><b>IT Help Desk</b></a><span class='small' style='color:#dbeafe'>v{esc(APP_VERSION)}</span>{nav}<button class='secondary' type='button' onclick='toggleTheme()'>Dark / light</button></header><main>{content}</main>{footer}<div id='toast'></div>{JS}</body></html>"
    def current_user(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        if "session" not in c:
            return None
        token = c["session"].value
        with db() as con:
            row = con.execute("""SELECT u.*,s.csrf FROM sessions s JOIN users u ON u.id=s.user_id
                                 WHERE s.token=? AND s.expires_at>? AND u.is_active=1""", (token, now())).fetchone()
        return row
    def read_form(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_UPLOAD + 1024 * 1024:
            raise ValueError("Upload too large. Maximum attachment size is 10 MB.")
        body = self.rfile.read(length)
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            return parse_multipart(body, ctype)
        parsed = parse_qs(body.decode(errors="ignore"))
        return {k: v[0] for k, v in parsed.items()}, []
    def require_user(self):
        user = self.current_user()
        if not user:
            self.redirect("/login"); return None
        path = urlparse(self.path).path
        if user["must_change_password"] and path not in ("/admin/setup", "/account/password", "/logout"):
            self.redirect("/admin/setup" if user["role"] == "super_admin" else "/account/password"); return None
        return user
    def rate_limited(self, store, key, limit, minutes):
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        hits = [t for t in store.get(key, []) if t > cutoff]
        store[key] = hits
        return len(hits) >= limit
    def record_hit(self, store, key):
        store.setdefault(key, []).append(datetime.now(timezone.utc))
    def check_csrf(self, user, form):
        if not hmac.compare_digest(form.get("csrf", ""), user["csrf"]):
            self.send_html(self.layout("Error", "<div class='error'>Invalid form token. Go back and try again.</div>", user), 400)
            return False
        return True
    def csrf(self, user):
        return f'<input type="hidden" name="csrf" value="{esc(user["csrf"])}">'
    def can_view(self, user, ticket):
        return user["role"] in ADMIN_ROLES or ticket["requester_id"] == user["id"] or ticket["agent_id"] == user["id"] or (user["role"] == "agent" and ticket["agent_id"] is None)
    def get_ticket(self, tid):
        with db() as con:
            return con.execute("""SELECT t.*,r.name requester_name,r.email requester_email,a.name agent_name
                                  FROM tickets t JOIN users r ON r.id=t.requester_id
                                  LEFT JOIN users a ON a.id=t.agent_id WHERE t.id=?""", (tid,)).fetchone()

    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path; q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if path == "/health":
            return self.send_json({"status": "ok", "version": APP_VERSION, "llm": llm_status()})
        if path == "/":
            user = self.current_user()
            return self.dashboard(user, q) if user else self.quick_page(q)
        if path == "/login":
            msg = "<div class='error'>Too many attempts. Try again in 15 minutes.</div>" if q.get("locked") else ("<div class='error'>Invalid username or password.</div>" if q.get("error") else ("<div class='ok'>You have been logged out.</div>" if q.get("logged_out") else ""))
            content = f"""<section class='hero'><div class='step'>STAFF FIRST</div><h1>Need help?<br>You do not need to log in.</h1>
            <p>Send a request in a few clicks, keep your ticket code, and track updates with your email or phone.</p>
            <div class='steps'><a class='step' style='color:#fff;text-decoration:none' href='/'>Send a request</a><a class='step' style='color:#fff;text-decoration:none' href='/track'>Track my request</a></div></section>
            <div class='card' style='max-width:460px;margin:24px auto'><h2>IT staff login</h2><p class='small'>For IT agents and administrators only.</p>{msg}
            <form method='post' action='/login'><label>Username</label><input name='email' type='text' required autocomplete='username' placeholder='admin'>
            <label>Password</label><input name='password' type='password' required autocomplete='current-password'><br><button>Login to dashboard</button></form></div>"""
            return self.send_html(self.layout("IT staff login", content))
        if path == "/api/llm-status":
            return self.send_json(llm_status())
        if path == "/api/smart-fill":
            return self.send_json({"error":"Use POST for Smart Fill."}, 405)
        if path == "/quick":
            return self.quick_page(q)
        if path == "/track":
            return self.track_page(q)
        if path == "/kb":
            return self.kb_page(q)
        m = re.fullmatch(r"/kb/(\d+)", path)
        if m:
            return self.kb_article(int(m.group(1)))
        if path == "/poster":
            return self.poster_page()
        if path in ("/reports", "/reports/export.csv"):
            user = self.require_user()
            if not user: return
            if user["role"] not in IT_ROLES:
                return self.send_html(self.layout("Access denied", "<div class='card'>Reports are for IT staff.</div>", user), 403)
            return self.report_export(user, q) if path.endswith(".csv") else self.reports_page(user, q)
        user = self.require_user()
        if not user: return
        if path == "/":
            if user["must_change_password"]:
                return self.redirect("/admin/setup" if user["role"] == "super_admin" else "/account/password")
            return self.dashboard(user, q)
        if path == "/tickets/new":
            with db() as con:
                cats = [r["name"] for r in con.execute("SELECT name FROM categories ORDER BY name")]
            tpl = QUICK_TEMPLATES.get(q.get("template", ""), ("", "", "medium", ""))
            options = "".join(f"<option {'selected' if c==tpl[1] else ''}>{esc(c)}</option>" for c in cats)
            pri = "".join(f"<option {'selected' if p==tpl[2] else ''}>{p}</option>" for p in PRIORITIES)
            template_links = " ".join(f"<a class='btn secondary' href='/tickets/new?template={k}'>{esc(v[0])}</a>" for k, v in QUICK_TEMPLATES.items())
            return self.send_html(self.layout("New ticket", f"""<div class='card'><h1>Submit ticket</h1>
            <p><b>Common issues:</b></p><p class='row'>{template_links}</p>
            <form method='post' action='/tickets' enctype='multipart/form-data'>{self.csrf(user)}
            <label>Title</label><input name='title' required maxlength='180' value='{esc(tpl[0])}'>
            <label>Description</label><textarea id='quick-description' name='description' required>{esc(tpl[3])}</textarea>
            <label>Location</label><input id='quick-branch' name='branch' placeholder='Office, department or site'>
            <label>Device</label><input name='device' placeholder='Laptop name, reception PC, printer name' value=''>
            <label>Phone</label><input name='contact_phone'>
            <label>Category</label><select name='category'>{options}</select>
            <label>Priority</label><select name='priority'>{pri}</select>
            <label>Attachment, screenshot or log, max 10 MB</label><input type='file' name='attachment'>
            <br><button>Create ticket</button></form></div>""", user))
        m = re.fullmatch(r"/ticket/(\d+)", path)
        if m:
            return self.ticket_page(user, int(m.group(1)))
        m = re.fullmatch(r"/attachment/(\d+)", path)
        if m:
            return self.download(user, int(m.group(1)))
        if path == "/account/password":
            return self.send_html(self.layout("Change password", f"<div class='card'><h1>Change password</h1><form method='post' action='/account/password'>{self.csrf(user)}<label>Current password</label><input type='password' name='current' required><label>New password, minimum 8 characters</label><input type='password' name='new' required minlength='8'><br><button>Change password</button></form></div>", user))
        if path.startswith("/admin/"):
            if user["role"] not in ADMIN_ROLES:
                return self.send_html(self.layout("Forbidden", "<div class='error'>Admin only.</div>", user), 403)
            if path == "/admin/setup":
                if user["role"] != "super_admin": return self.send_html(self.layout("Forbidden", "<div class='error'>Super admin only.</div>", user), 403)
                return self.admin_setup(user)
            if path == "/admin/users": return self.admin_users(user)
            if path == "/admin/categories": return self.admin_categories(user)
            if path == "/admin/notifications": return self.admin_notifications(user)
            if path == "/admin/kb": return self.admin_kb(user)
        return self.send_html(self.layout("Not found", "<div class='card'>Not found.</div>", user), 404)

    def public_token(self):
        token = secrets.token_urlsafe(24)
        PUBLIC_TOKENS[token] = datetime.now(timezone.utc) + timedelta(hours=2)
        return token
    def valid_public_token(self, form):
        exp = PUBLIC_TOKENS.pop(form.get("public_token", ""), None)
        return bool(exp and exp > datetime.now(timezone.utc)) and not form.get("website")
    def quick_page(self, q, message=""):
        tpl_key = q.get("template", "")
        tpl = QUICK_TEMPLATES.get(tpl_key, ("", "other", "medium", ""))
        smart_text = q.get("smart", "").strip()
        smart = smart_fill(smart_text) if smart_text else None
        if smart:
            tpl = (smart["title"], smart["category"], smart["priority"], smart["description"])
            tpl_key = "smart"
        tiles = ""
        for key, value in QUICK_TEMPLATES.items():
            gradient, art = TILE_ART[key]
            selected = " selected" if key == tpl_key else ""
            tiles += f"<a class='tile{selected}' data-title='{esc(value[0])}' data-category='{esc(value[1])}' data-priority='{esc(value[2])}' data-description='{esc(value[3])}' href='/quick?template={key}#send'><div class='tile-art' style='background:{gradient}'><svg viewBox='0 0 64 64' aria-hidden='true'>{art}</svg></div><b>{esc(value[0])}</b><span>Tap once, we fill the rest</span></a>"
        with db() as con:
            articles = con.execute("SELECT id,title FROM kb_articles ORDER BY title LIMIT 4").fetchall()
        kb_links = "".join(f"<li><a href='/kb/{a['id']}'>{esc(a['title'])}</a></li>" for a in articles)
        whatsapp = os.environ.get("IT_WHATSAPP", "").strip()
        wa = f"<p><a class='btn secondary' href='https://wa.me/{esc(re.sub(r'[^0-9]', '', whatsapp))}?text={quote('Hello IT, I need help with: ')}'>Message IT on WhatsApp</a></p>" if whatsapp else ""
        display = "block" if tpl_key else "none"
        if True:
            form = f"""<div class='card quick-form' id='send' style='display:{display}'><h2 id='quick-heading'>Almost done: {esc(tpl[0] or 'pick an issue above')}</h2>
            <p>Add your name and one contact, then press send. That is click two.</p>
            <form method='post' action='/quick' enctype='multipart/form-data'>
            <input type='hidden' name='public_token' value='{self.public_token()}'>
            <input name='website' style='display:none' tabindex='-1' autocomplete='off'>
            <input type='hidden' id='quick-title' name='title' value='{esc(tpl[0])}'>
            <input type='hidden' id='quick-category' name='category' value='{esc(tpl[1])}'>
            <input type='hidden' id='quick-priority' name='priority' value='{esc(tpl[2])}'>
            <div class='two'><div><label>Your name</label><input id='quick-name' name='name' required autocomplete='name' placeholder='Full name'></div>
            <div><label>Email or phone</label><input name='phone' required autocomplete='email' placeholder='For tracking updates'></div></div>
            <p id='smart-checks' class='ok' style='display:none'></p><label>What happened? Edit only if needed</label><textarea id='quick-description' name='description' required>{esc(tpl[3])}</textarea>
            <details><summary>Add location, device or screenshot (optional)</summary>
            <div class='two'><div><label>Location / department</label><input id='quick-branch' name='branch' placeholder='Office, department or site' value='{esc(smart['branch'] if smart else '')}'></div>
            <div><label>Device</label><input id='quick-device' name='device' placeholder='Laptop name, PC or printer' value=''></div></div>
            <label>Screenshot or file, max 10 MB</label><input type='file' name='attachment'></details>
            <button class='big-send'>Send request to IT</button></form></div>"""
        hero_art = """<svg class='hero-art' viewBox='0 0 420 260' aria-hidden='true'><defs><linearGradient id='g' x1='0' x2='1'><stop offset='0' stop-color='#fff' stop-opacity='.95'/><stop offset='1' stop-color='#a5f3fc'/></linearGradient></defs><rect x='70' y='35' width='250' height='160' rx='18' fill='url(#g)' opacity='.92'/><rect x='92' y='58' width='206' height='18' rx='9' fill='#2563eb'/><rect x='92' y='92' width='130' height='14' rx='7' fill='#93c5fd'/><rect x='92' y='120' width='170' height='14' rx='7' fill='#bfdbfe'/><circle cx='318' cy='158' r='48' fill='#22c55e'/><path d='M295 158l16 16 32-36' fill='none' stroke='white' stroke-width='11' stroke-linecap='round' stroke-linejoin='round'/><path d='M45 220h330' stroke='white' stroke-width='8' stroke-linecap='round' opacity='.65'/></svg>"""
        content = f"""<section class='hero'><div class='step'>IT HELP DESK</div><h1>Need IT help?<br>Send it in 2 clicks.</h1>
        <p>No account. No password. Pick the picture that matches your problem, add your name and contact, then send.</p>
        <div class='steps'><span class='step'>1. Pick an issue</span><span class='step'>2. Name + contact</span><span class='step'>3. Press send</span></div><p><a class='btn' style='background:#fff;color:#12355b;font-weight:800' href='#issues'>Start my request</a> <a class='btn secondary' href='/track'>Track existing request</a></p>{hero_art}</section>
        {message}<h2 id='issues'>What do you need help with?</h2><div class='tile-grid'>{tiles}</div>{form}{wa}
        <div class='card'><h2>Prefer to describe it yourself?</h2>
        <form id='smart-form' method='get' action='/quick'><label>One sentence is enough</label>
        <input id='smart-text' name='smart' value='{esc(smart_text)}' placeholder='My laptop will not connect to Wi-Fi in the office'>
        <br><button id='smart-btn'>Smart fill</button> <span class='small'>Runs locally. Engine: {esc(smart['engine'] if smart else ('tiny local LLM (' + os.environ.get('OLLAMA_MODEL','') + ')' if os.environ.get('OLLAMA_MODEL') else 'offline rules'))}.</span></form>
        <p><a href='/track'>Track an existing request</a> | <a href='/kb'>Help articles</a> | <a href='/login'>IT staff login</a></p>
        <h3>Quick fixes</h3><ul>{kb_links}</ul></div>"""
        return self.send_html(self.layout("Quick IT request", content))
    def track_page(self, q, ticket=None, comments=None, message=""):
        detail = ""
        if ticket:
            public_comments = "".join(f"<div class='comment'><b>{esc(c['name'])}</b> <span class='small'>{esc(c['created_at'][:16].replace('T',' '))} UTC</span><p>{esc(c['message']).replace(chr(10),'<br>')}</p></div>" for c in (comments or []))
            rating = ""
            if ticket["status"] in ("Resolved", "Closed") and not ticket["satisfaction_rating"]:
                rating = f"""<form method='post' action='/track/rate'><input type='hidden' name='public_token' value='{self.public_token()}'>
                <input type='hidden' name='code' value='{esc(ticket['ticket_code'])}'><input type='hidden' name='contact' value='{esc(q.get('contact',''))}'>
                <label>How was the support? 1 poor, 5 excellent</label><select name='rating'><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select>
                <label>Comment, optional</label><input name='comment'><br><button>Send rating</button></form>"""
            elif ticket["satisfaction_rating"]:
                rating = f"<p><b>Your rating:</b> {ticket['satisfaction_rating']}/5</p>"
            detail = f"""<div class='card'><h2>{esc(ticket['ticket_code'])}: {esc(ticket['title'])}</h2>
            <p><span class='badge'>{esc(ticket['status'])}</span> <span class='badge {esc(ticket['priority'])}'>{esc(ticket['priority'])}</span>
            <span class='badge'>SLA: {esc(sla_label(ticket))}</span></p>
            <p>{esc(ticket['description']).replace(chr(10),'<br>')}</p>
            <p class='small'>Location: {esc(ticket['branch'] or '-')} | Device: {esc(ticket['device'] or '-')} | Agent: {esc(ticket['agent_name'] or 'Waiting for IT')}</p>
            <h3>Updates</h3>{public_comments or '<p>No updates yet.</p>'}
            <form method='post' action='/track/reply'><input type='hidden' name='public_token' value='{self.public_token()}'>
            <input type='hidden' name='code' value='{esc(ticket['ticket_code'])}'><input type='hidden' name='contact' value='{esc(q.get('contact',''))}'>
            <label>Add a reply</label><textarea name='message' required></textarea><br><button>Send reply</button></form>{rating}</div>"""
        content = f"""<p class='crumbs'><a href='/'>Send request</a> / Track request</p><div class='card'><h1>Track your request</h1>{message}
        <form method='post' action='/track'><input type='hidden' name='public_token' value='{self.public_token()}'>
        <label>Ticket code</label><input name='code' required placeholder='TKT-000001' value='{esc(q.get('code',''))}'>
        <label>Email or phone used on the request</label><input name='contact' required value='{esc(q.get('contact',''))}'>
        <br><button>Track</button></form><p><a href='/quick'>Send a new request</a></p></div>{detail}"""
        return self.send_html(self.layout("Track request", content))
    def find_public_ticket(self, code, contact):
        code, contact = code.strip().upper(), contact.strip().lower()
        with db() as con:
            ticket = con.execute("""SELECT t.*,r.name requester_name,r.email requester_email,a.name agent_name
                FROM tickets t JOIN users r ON r.id=t.requester_id LEFT JOIN users a ON a.id=t.agent_id
                WHERE t.ticket_code=?""", (code,)).fetchone()
            if not ticket:
                return None, []
            contacts = {(ticket["requester_contact"] or "").lower(), (ticket["contact_phone"] or "").lower(), ticket["requester_email"].lower()}
            if contact not in contacts:
                return None, []
            comments = con.execute("""SELECT c.*,u.name FROM comments c JOIN users u ON u.id=c.user_id
                WHERE c.ticket_id=? AND c.is_internal=0 ORDER BY c.created_at""", (ticket["id"],)).fetchall()
        return ticket, comments
    def kb_page(self, q):
        search = q.get("q", "").strip()
        with db() as con:
            if search:
                rows = con.execute("SELECT * FROM kb_articles WHERE title LIKE ? OR body LIKE ? ORDER BY title", (f"%{search}%", f"%{search}%")).fetchall()
            else:
                rows = con.execute("SELECT * FROM kb_articles ORDER BY category,title").fetchall()
        items = "".join(f"<div class='card'><h3><a href='/kb/{a['id']}'>{esc(a['title'])}</a></h3><span class='badge'>{esc(a['category'] or 'general')}</span><p>{esc(a['body'][:180])}</p></div>" for a in rows)
        content = f"""<p class='crumbs'><a href='/'>Send request</a> / Help articles</p><h1>Knowledge base</h1><div class='card'><form method='get' class='row'>
        <div style='flex:1'><label>Search help articles</label><input name='q' value='{esc(search)}' placeholder='printer, internet, login'></div><button>Search</button></form>
        <p>Still stuck? <a href='/quick'>Send a quick request, no account needed</a>.</p></div>{items or '<div class=card>No articles found.</div>'}"""
        return self.send_html(self.layout("Knowledge base", content))
    def kb_article(self, aid):
        with db() as con:
            a = con.execute("SELECT * FROM kb_articles WHERE id=?", (aid,)).fetchone()
        if not a:
            return self.send_html(self.layout("Not found", "<div class='card'>Article not found.</div>"), 404)
        content = f"<p class='crumbs'><a href='/'>Send request</a> / <a href='/kb'>Help articles</a> / {esc(a['title'])}</p><div class='card'><h1>{esc(a['title'])}</h1><span class='badge'>{esc(a['category'] or 'general')}</span><p>{esc(a['body']).replace(chr(10),'<br>')}</p><p><a class='btn' href='/quick'>Still need help? Send quick request</a></p></div>"
        return self.send_html(self.layout(a["title"], content))
    def poster_page(self):
        host = self.headers.get("Host", f"localhost:{PORT}")
        quick_url = public_base_url(host)
        whatsapp = os.environ.get("IT_WHATSAPP", "").strip()
        wa = f"<p>WhatsApp IT: <b>{esc(whatsapp)}</b></p>" if whatsapp else ""
        content = f"""<div class='card' style='text-align:center;padding:42px'><h1 style='font-size:44px'>Need IT help?</h1>
        <p style='font-size:24px'>No account. No password.</p>
        <div style='margin:18px auto;max-width:320px'>{qr_svg(quick_url)}</div>
        <p style='font-size:24px'><b>Scan with your phone camera</b></p>
        <p style='font-size:24px'><b>{esc(quick_url)}</b></p>
        <p style='font-size:21px'>Open the link, tap the picture for your issue, add name and contact, then send.<br>Keep your ticket code to track updates.</p>
        {wa}<p>Work stopped for a whole team? Send the request, then call IT immediately.</p>
        <button onclick='window.print()'>Print this poster</button></div>"""
        return self.send_html(self.layout("Staff poster", content))
    def admin_kb(self, user):
        with db() as con:
            rows = con.execute("SELECT * FROM kb_articles ORDER BY title").fetchall()
            canned = con.execute("SELECT * FROM canned_responses ORDER BY title").fetchall()
        articles = "".join(f"<tr><td>{esc(a['title'])}</td><td>{esc(a['category'] or '')}</td><td><form class='inline' method='post' action='/admin/kb/{a['id']}/delete'>{self.csrf(user)}<button class='danger'>Delete</button></form></td></tr>" for a in rows)
        cans = "".join(f"<tr><td>{esc(c['title'])}</td><td>{esc(c['body'])}</td></tr>" for c in canned)
        content = f"""<div class='card'><h1>Knowledge base</h1><form method='post' action='/admin/kb'>{self.csrf(user)}
        <label>Title</label><input name='title' required><label>Category</label><input name='category'>
        <label>Article</label><textarea name='body' required></textarea><br><button>Add article</button></form></div>
        <div class='card'><table><tr><th>Title</th><th>Category</th><th></th></tr>{articles}</table></div>
        <div class='card'><h2>Canned responses</h2><form method='post' action='/admin/canned'>{self.csrf(user)}
        <label>Title</label><input name='title' required><label>Response</label><textarea name='body' required></textarea><br><button>Add canned response</button></form>
        <table><tr><th>Title</th><th>Response</th></tr>{cans}</table></div>"""
        return self.send_html(self.layout("Manage KB", content, user))

    def report_range(self, q):
        today = datetime.now(timezone.utc).date()
        period = q.get("period", "weekly")
        if period == "monthly":
            start = today.replace(day=1); end = today
        elif period == "custom":
            try:
                start = datetime.fromisoformat(q.get("start", "")).date()
                end = datetime.fromisoformat(q.get("end", "")).date()
            except Exception:
                start, end = today - timedelta(days=6), today
        else:
            period = "weekly"; start, end = today - timedelta(days=6), today
        if end < start: start, end = end, start
        return period, start, end

    def report_rows(self, user, start, end):
        where = ["date(t.created_at) BETWEEN ? AND ?"]; params = [start.isoformat(), end.isoformat()]
        if user["role"] == "agent":
            where.append("t.agent_id=?"); params.append(user["id"])
        sql = """SELECT t.*,r.name requester_name,a.name agent_name FROM tickets t
                 JOIN users r ON r.id=t.requester_id LEFT JOIN users a ON a.id=t.agent_id
                 WHERE """ + " AND ".join(where) + " ORDER BY t.created_at"
        with db() as con:
            return con.execute(sql, params).fetchall()

    def reports_page(self, user, q):
        period, start, end = self.report_range(q); rows = self.report_rows(user, start, end)
        total = len(rows); resolved = sum(1 for r in rows if r["status"] in ("Resolved", "Closed"))
        open_count = total - resolved
        durations = []
        for r in rows:
            if r["resolved_at"]:
                durations.append((datetime.fromisoformat(r["resolved_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 3600)
        avg = sum(durations) / len(durations) if durations else None
        def breakdown(field):
            counts = {}
            for r in rows: counts[r[field] or "Unassigned"] = counts.get(r[field] or "Unassigned", 0) + 1
            return "".join(f"<tr><td>{esc(k)}</td><td>{v}</td></tr>" for k, v in sorted(counts.items(), key=lambda x: -x[1])) or "<tr><td colspan=2>No data</td></tr>"
        export_q = f"period={period}&start={start}&end={end}"
        content = f"""<p class='crumbs'><a href='/'>Dashboard</a> / Reports</p><h1>Reports</h1>
        <div class='card'><form method='get' class='filters'>
        <div><label>Period</label><select name='period'><option value='weekly' {'selected' if period=='weekly' else ''}>Weekly, last 7 days</option><option value='monthly' {'selected' if period=='monthly' else ''}>Monthly, this month</option><option value='custom' {'selected' if period=='custom' else ''}>Custom</option></select></div>
        <div><label>Start</label><input type='date' name='start' value='{start}'></div>
        <div><label>End</label><input type='date' name='end' value='{end}'></div>
        <div><button>Run report</button> <a class='btn secondary' href='/reports/export.csv?{export_q}'>Export CSV</a></div></form>
        <p class='small'>Showing tickets created from {start} to {end} UTC.</p></div>
        <div class='grid'><div class='card'><div class='metric'>{total}</div>Total tickets</div>
        <div class='card'><div class='metric'>{open_count}</div>Still open</div>
        <div class='card'><div class='metric'>{resolved}</div>Resolved or closed</div>
        <div class='card'><div class='metric'>{('%.1f h' % avg) if avg is not None else 'N/A'}</div>Average resolution</div></div>
        <div class='grid'><div class='card'><h2>By status</h2><table>{breakdown('status')}</table></div>
        <div class='card'><h2>By category</h2><table>{breakdown('category')}</table></div>
        <div class='card'><h2>By priority</h2><table>{breakdown('priority')}</table></div>
        <div class='card'><h2>By location</h2><table>{breakdown('branch')}</table></div></div>"""
        return self.send_html(self.layout("Reports", content, user))

    def csv_safe(self, value):
        text = "" if value is None else str(value)
        stripped = text.lstrip(" \t\r\n")
        return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") or stripped[:1] in ("=", "+", "-", "@") else text
    def report_export(self, user, q):
        period, start, end = self.report_range(q); rows = self.report_rows(user, start, end)
        out = io.StringIO(); writer = csv.writer(out)
        writer.writerow(["ticket_code","title","description","category","priority","status","location","device","requester","agent","created_at","updated_at","resolved_at","sla_due_at","satisfaction_rating"])
        for r in rows:
            writer.writerow([self.csv_safe(v) for v in [r["ticket_code"],r["title"],r["description"],r["category"],r["priority"],r["status"],r["branch"],r["device"],r["requester_name"],r["agent_name"] or "",r["created_at"],r["updated_at"],r["resolved_at"] or "",r["sla_due_at"] or "",r["satisfaction_rating"] or ""]])
        data = out.getvalue().encode()
        self.send_response(200); self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename=ticket-report-{period}-{start}-to-{end}.csv")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def dashboard(self, user, q):
        where, params = [], []
        if user["role"] == "requester":
            where.append("t.requester_id=?"); params.append(user["id"])
        elif user["role"] == "agent" and q.get("queue") != "unassigned":
            where.append("t.agent_id=?"); params.append(user["id"])
        elif user["role"] == "agent":
            where.append("t.agent_id IS NULL")
        for field, col in [("status", "t.status"), ("category", "t.category"), ("priority", "t.priority")]:
            if q.get(field):
                where.append(f"{col}=?"); params.append(q[field])
        if user["role"] in ADMIN_ROLES and q.get("agent_id"):
            where.append("t.agent_id=?"); params.append(q["agent_id"])
        view = q.get("view", "")
        if view == "urgent":
            where.append("t.priority IN ('urgent','high') AND t.status NOT IN ('Resolved','Closed')")
        elif view == "unassigned":
            where.append("t.agent_id IS NULL AND t.status NOT IN ('Resolved','Closed')")
        elif view == "sla":
            where.append("t.status NOT IN ('Resolved','Closed') AND t.sla_due_at IS NOT NULL AND t.sla_due_at <= datetime('now','+2 hours')")
        elif view == "quick":
            where.append("t.source='quick'")
        if q.get("search"):
            where.append("(t.ticket_code LIKE ? OR t.title LIKE ? OR t.description LIKE ? OR r.name LIKE ? OR t.branch LIKE ? OR t.device LIKE ?)")
            term = f"%{q['search']}%"; params += [term] * 6
        sql = """SELECT t.*,r.name requester_name,a.name agent_name FROM tickets t
                 JOIN users r ON r.id=t.requester_id LEFT JOIN users a ON a.id=t.agent_id"""
        if where: sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,t.created_at DESC"
        with db() as con:
            tickets = con.execute(sql, params).fetchall()
            cats = [r["name"] for r in con.execute("SELECT name FROM categories ORDER BY name")]
            agents = con.execute("SELECT id,name FROM users WHERE role IN ('agent','admin','super_admin') AND is_active=1 ORDER BY name").fetchall()
            scope = "" if user["role"] in ADMIN_ROLES else ("WHERE requester_id=?" if user["role"] == "requester" else "WHERE agent_id=?")
            scope_params = () if user["role"] in ADMIN_ROLES else (user["id"],)
            open_count = con.execute(f"SELECT COUNT(*) c FROM tickets {scope} {'AND' if scope else 'WHERE'} status NOT IN ('Resolved','Closed')", scope_params).fetchone()["c"]
            avg = con.execute(f"SELECT AVG((julianday(resolved_at)-julianday(created_at))*24) h FROM tickets {scope} {'AND' if scope else 'WHERE'} resolved_at IS NOT NULL", scope_params).fetchone()["h"]
            by_cat = con.execute(f"SELECT category,COUNT(*) c FROM tickets {scope} GROUP BY category ORDER BY c DESC", scope_params).fetchall()
            csat = con.execute(f"SELECT AVG(satisfaction_rating) r,COUNT(satisfaction_rating) c FROM tickets {scope}", scope_params).fetchone()
            sla_bad = con.execute(f"SELECT COUNT(*) c FROM tickets {scope} {'AND' if scope else 'WHERE'} status NOT IN ('Resolved','Closed') AND sla_due_at < datetime('now')", scope_params).fetchone()["c"]
        def opts(values, current):
            return "<option value=''>All</option>" + "".join(f"<option {'selected' if v==current else ''}>{esc(v)}</option>" for v in values)
        agent_filter = ""
        if user["role"] in ADMIN_ROLES:
            agent_filter = "<div><label>Agent</label><select name='agent_id'><option value=''>All</option>" + "".join(
                f"<option value='{a['id']}' {'selected' if str(a['id'])==q.get('agent_id') else ''}>{esc(a['name'])}</option>" for a in agents) + "</select></div>"
        queue = ""
        if user["role"] == "agent":
            queue = f"<div><label>Queue</label><select name='queue'><option value='assigned'>Assigned to me</option><option value='unassigned' {'selected' if q.get('queue')=='unassigned' else ''}>Unassigned, claimable</option></select></div>"
        rows = "".join(f"""<tr data-status='{esc(t['status'])}' data-search='{esc((t['ticket_code']+' '+t['title']+' '+t['requester_name']+' '+(t['branch'] or '')+' '+(t['device'] or '')).lower())}'><td><a href='/ticket/{t['id']}'>{esc(t['ticket_code'])}</a></td><td>{esc(t['title'])}</td>
          <td>{esc(t['category'])}</td><td><span class='badge {esc(t['priority'])}'>{esc(t['priority'])}</span></td>
          <td>{esc(t['status'])}</td><td>{esc(sla_label(t))}</td><td>{esc(t['requester_name'])}<br><span class='small'>{esc(t['branch'] or '')} {esc(t['device'] or '')}</span></td><td>{esc(t['agent_name'] or 'Unassigned')}</td><td>{esc(t['created_at'][:16].replace('T',' '))}</td></tr>""" for t in tickets)
        cat_text = ", ".join(f"{esc(r['category'])}: {r['c']}" for r in by_cat) or "No tickets yet"
        content = f"""<p class='crumbs'>Dashboard / Tickets</p><h1>{'All tickets' if user['role'] in ADMIN_ROLES else 'My tickets'}</h1>
        <div class='grid'><div class='card'><div class='metric'>{open_count}</div>Open tickets</div>
        <div class='card'><div class='metric'>{('%.1f h' % avg) if avg is not None else 'N/A'}</div>Average resolution time</div>
        <div class='card'><div class='metric'>{sla_bad}</div>SLA breached, still open</div>
        <div class='card'><div class='metric'>{('%.1f/5' % csat['r']) if csat['r'] is not None else 'N/A'}</div>Satisfaction, {csat['c']} ratings</div>
        <div class='card'><b>Tickets by category</b><p>{cat_text}</p></div></div>
        <p class='row'><a class='btn secondary' href='/'>All</a><a class='btn secondary' href='/?view=urgent'>Urgent and high</a>
        <a class='btn secondary' href='/?view=unassigned'>Unassigned</a><a class='btn secondary' href='/?view=sla'>SLA risk</a>
        <a class='btn secondary' href='/?view=quick'>Quick requests</a><a class='btn' href='/quick'>Staff quick request link</a></p>
        <div class='card'><form method='get' class='filters'>{queue}
        <div><label>Search</label><input name='search' value='{esc(q.get('search',''))}' placeholder='code, title, location, device, staff'></div>
        <div><label>Status</label><select name='status'>{opts(STATUSES,q.get('status',''))}</select></div>
        <div><label>Category</label><select name='category'>{opts(cats,q.get('category',''))}</select></div>
        <div><label>Priority</label><select name='priority'>{opts(PRIORITIES,q.get('priority',''))}</select></div>
        {agent_filter}<div><button>Filter</button> <a class='btn secondary' href='/'>Reset</a></div></form></div>
        <div class='card'><p><span class='live-dot'></span>Live view checks for updates every 30 seconds. <button id='refresh-note' class='secondary' style='display:none' onclick='location.reload()'>Refresh now</button></p><table id='ticket-table'><thead><tr><th>ID</th><th>Title</th><th>Category</th><th>Priority</th><th>Status</th><th>SLA</th><th>Requester</th><th>Agent</th><th>Created UTC</th></tr></thead><tbody>
        {rows or '<tr><td colspan=9>No tickets found.</td></tr>'}</tbody></table></div>"""
        return self.send_html(self.layout("Dashboard", content, user))

    def ticket_page(self, user, tid):
        ticket = self.get_ticket(tid)
        if not ticket or not self.can_view(user, ticket):
            return self.send_html(self.layout("Not found", "<div class='card'>Ticket not found or access denied.</div>", user), 404)
        with db() as con:
            comments = con.execute("""SELECT c.*,u.name,u.role FROM comments c JOIN users u ON u.id=c.user_id
                                      WHERE c.ticket_id=? ORDER BY c.created_at""", (tid,)).fetchall()
            attachments = con.execute("SELECT * FROM attachments WHERE ticket_id=? ORDER BY created_at", (tid,)).fetchall()
            agents = con.execute("SELECT id,name FROM users WHERE role IN ('agent','admin','super_admin') AND is_active=1 ORDER BY name").fetchall()
            canned = con.execute("SELECT * FROM canned_responses ORDER BY title").fetchall()
        visible = [c for c in comments if user["role"] != "requester" or not c["is_internal"]]
        comment_html = "".join(f"<div class='comment {'internal' if c['is_internal'] else ''}'><b>{esc(c['name'])}</b> <span class='small'>{esc(c['role'])} | {esc(c['created_at'][:16].replace('T',' '))} UTC{' | Internal note' if c['is_internal'] else ''}</span><p>{esc(c['message']).replace(chr(10),'<br>')}</p></div>" for c in visible)
        att_html = "".join(f"<li><a href='/attachment/{a['id']}'>{esc(a['filename'])}</a> <span class='small'>({a['size']} bytes)</span></li>" for a in attachments) or "<li>No attachments</li>"
        controls = ""
        if user["role"] in IT_ROLES:
            if ticket["agent_id"] is None:
                controls += f"<form method='post' action='/ticket/{tid}/claim'>{self.csrf(user)}<button>Claim ticket</button></form>"
            if user["role"] in ADMIN_ROLES or ticket["agent_id"] == user["id"]:
                status_opts = "".join(f"<option {'selected' if s==ticket['status'] else ''}>{s}</option>" for s in STATUSES)
                controls += f"""<form method='post' action='/ticket/{tid}/status' class='row'>{self.csrf(user)}
                <div style='min-width:200px'><label>Status</label><select name='status'>{status_opts}</select></div><button>Update status</button></form>"""
            if user["role"] in ADMIN_ROLES:
                agent_opts = "<option value=''>Unassigned</option>" + "".join(f"<option value='{a['id']}' {'selected' if a['id']==ticket['agent_id'] else ''}>{esc(a['name'])}</option>" for a in agents)
                controls += f"""<form method='post' action='/ticket/{tid}/assign' class='row'>{self.csrf(user)}
                <div style='min-width:220px'><label>Assign agent</label><select name='agent_id'>{agent_opts}</select></div><button>Assign</button></form>"""
        internal_box = "<label><input type='checkbox' name='is_internal' value='1' style='width:auto'> Internal note, hidden from requester</label>" if user["role"] in IT_ROLES else ""
        canned_html = ""
        if user["role"] in IT_ROLES:
            opts = "".join(f"<option value='{c['id']}'>{esc(c['title'])}</option>" for c in canned)
            canned_html = f"""<form method='post' action='/ticket/{tid}/canned' class='row'>{self.csrf(user)}
            <div style='min-width:260px'><label>Canned response</label><select name='canned_id'>{opts}</select></div>
            <button class='secondary'>Send canned response</button></form>"""
        rating_html = ""
        if ticket["satisfaction_rating"]:
            rating_html = f"<p><b>Satisfaction:</b> {ticket['satisfaction_rating']}/5 {esc(ticket['satisfaction_comment'] or '')}</p>"
        elif user["role"] == "requester" and ticket["status"] in ("Resolved", "Closed"):
            rating_html = f"""<form method='post' action='/ticket/{tid}/rate'>{self.csrf(user)}
            <label>Rate support, 1 poor to 5 excellent</label><select name='rating'><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select>
            <label>Comment, optional</label><input name='comment'><br><button>Send rating</button></form>"""
        content = f"""<p class='crumbs'><a href='/'>Dashboard</a> / {esc(ticket['ticket_code'])}</p><div class='card' id='ticket-detail'><p><span class='live-dot'></span>Live ticket view. <button id='refresh-note' class='secondary' style='display:none' onclick='location.reload()'>New update, refresh</button></p><h1>{esc(ticket['ticket_code'])}: {esc(ticket['title'])}</h1>
        <p><span class='badge {esc(ticket['priority'])}'>{esc(ticket['priority'])}</span> <span class='badge'>{esc(ticket['status'])}</span> <span class='badge'>{esc(ticket['category'])}</span> <span class='badge'>SLA: {esc(sla_label(ticket))}</span> <span class='badge'>Source: {esc(ticket['source'] or 'web')}</span></p>
        <p>{esc(ticket['description']).replace(chr(10),'<br>')}</p>
        <p class='small'>Requester: {esc(ticket['requester_name'])} ({esc(ticket['requester_contact'] or ticket['requester_email'])}) | Phone: {esc(ticket['contact_phone'] or '-')} | Agent: {esc(ticket['agent_name'] or 'Unassigned')}<br>
        Location: {esc(ticket['branch'] or '-')} | Device: {esc(ticket['device'] or '-')} | SLA due: {esc(ticket['sla_due_at'] or '-')}<br>
        Created: {esc(ticket['created_at'])} | Updated: {esc(ticket['updated_at'])}</p>{rating_html}{controls}{canned_html}
        <h3>Attachments</h3><ul>{att_html}</ul></div>
        <div class='card'><h2>Comments</h2>{comment_html or '<p>No comments yet.</p>'}
        <form method='post' action='/ticket/{tid}/comment' enctype='multipart/form-data'>{self.csrf(user)}
        <label>Add comment</label><textarea name='message' required></textarea>{internal_box}
        <label>Attach file, optional</label><input type='file' name='attachment'><br><button>Add comment</button></form></div>"""
        return self.send_html(self.layout(ticket["ticket_code"], content, user))

    def validate_attachments(self, files):
        allowed = {".png",".jpg",".jpeg",".gif",".webp",".pdf",".txt",".log",".csv",".docx",".xlsx",".zip"}
        signatures = {
            ".png": (b"\x89PNG\r\n\x1a\n",),
            ".jpg": (b"\xff\xd8\xff",),
            ".jpeg": (b"\xff\xd8\xff",),
            ".gif": (b"GIF87a", b"GIF89a"),
            ".pdf": (b"%PDF-",),
            ".docx": (b"PK\x03\x04",),
            ".xlsx": (b"PK\x03\x04",),
            ".zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
        }
        for f in files:
            data = f["data"]
            if len(data) > MAX_UPLOAD:
                raise ValueError("Attachment exceeds 10 MB.")
            ext = Path(f["filename"]).suffix.lower()
            if ext not in allowed:
                raise ValueError("Attachment type not allowed. Use image, PDF, text, log, CSV, Word, Excel or ZIP.")
            if ext == ".webp":
                valid = len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
            elif ext in signatures:
                valid = any(data.startswith(sig) for sig in signatures[ext])
            else:
                valid = b"\x00" not in data
                if valid:
                    try: data.decode("utf-8")
                    except UnicodeDecodeError:
                        try: data.decode("cp1252")
                        except UnicodeDecodeError: valid = False
            if not valid:
                raise ValueError("Attachment content does not match its file type.")
    def save_attachment(self, ticket_id, user_id, files):
        self.validate_attachments(files)
        for f in files:
            stored = f"{uuid.uuid4().hex}_{re.sub(r'[^A-Za-z0-9._-]', '_', f['filename'])}"
            folder = ATTACH_DIR / str(ticket_id); folder.mkdir(parents=True, exist_ok=True)
            (folder / stored).write_bytes(f["data"])
            with db() as con:
                con.execute("INSERT INTO attachments(ticket_id,uploaded_by,filename,stored_name,content_type,size,created_at) VALUES(?,?,?,?,?,?,?)",
                            (ticket_id, user_id, f["filename"], stored, f["content_type"], len(f["data"]), now()))

    def download(self, user, aid):
        with db() as con:
            a = con.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone()
        if not a:
            return self.send_html("Not found", 404)
        ticket = self.get_ticket(a["ticket_id"])
        if not ticket or not self.can_view(user, ticket):
            return self.send_html("Forbidden", 403)
        path = ATTACH_DIR / str(a["ticket_id"]) / a["stored_name"]
        if not path.exists():
            return self.send_html("File missing", 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", a["content_type"] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(a['filename'])}")
        self.end_headers(); self.wfile.write(data)

    def admin_setup(self, user, message=""):
        current_url = get_setting("public_base_url", os.environ.get("PUBLIC_BASE_URL", ""))
        current_ip = get_setting("server_ip", os.environ.get("SERVER_IP", "")) or detected_server_ip()
        preview_url = public_base_url(self.headers.get("Host", f"localhost:{PORT}"))
        llm = llm_status()
        llm_block = f"<div class='{'ok' if llm['ok'] else 'error'}'><b>Smart Fill LLM:</b> {esc(llm['message'])}<br>Model: {esc(llm['model'])}<br>Ollama: {esc(llm['url'])}</div>"
        if not llm["ok"]:
            llm_block += """<p class='small'><b>Local Windows:</b> install Ollama for Windows, run <b>ollama pull qwen2.5:0.5b</b>, confirm <b>ollama list</b>, then restart ticketing. <b>Docker:</b> Ollama container downloads Qwen on first start; check <b>docker exec it-ticketing-ollama ollama list</b>. If LLM is down, Smart Fill still works with offline rules.</p>"""
        current_backup = str(effective_backup_dir())
        password_block = "<p class='error'>First login setup: change the admin password before continuing.</p>" if user["must_change_password"] else ""
        content = f"""<div class='card'><h1>Admin setup</h1>{message}{password_block}{llm_block}
        <form method='post' action='/admin/setup'>{self.csrf(user)}
        <label>New admin password {'required' if user['must_change_password'] else 'optional'}, minimum 8 characters</label>
        <input type='password' name='new_password' minlength='8' {'required' if user['must_change_password'] else ''}>
        <label>Server IP address for phone QR code</label>
        <input name='server_ip' value='{esc(current_ip)}' placeholder='192.168.1.50' required>
        <p class='small'>Run <b>ipconfig</b> on server PC and enter its IPv4 address. QR code will open <b>http://SERVER-IP:8080/</b> on staff phones. Reserve this IP in router DHCP so it does not change.</p>
        <label>Custom DNS staff URL, optional override</label>
        <input name='public_base_url' value='{esc(current_url)}' placeholder='http://helpdesk.local:8080'>
        <p class='small'>Use any local DNS name you control. DNS must point that name to this server fixed IP. Poster QR and printed link will use this URL.</p>
        <label>Backup folder</label>
        <input name='backup_dir' value='{esc(current_backup)}' placeholder='D:\\ITTicketingBackups'>
        <p class='small'>Default is D:\\ITTicketingBackups when drive D exists, otherwise the local backups folder.</p>
        <h2>Add first IT staff, optional</h2>
        <label>Name</label><input name='staff_name'>
        <label>Email or username</label><input name='staff_email'>
        <label>Temporary password</label><input type='password' name='staff_password' minlength='8'>
        <p class='small'>IT staff are agents. Admin can assign tickets to them, and they can claim unassigned tickets.</p>
        <br><button>Save setup</button></form>
        <h2>Phone QR preview</h2><p>Current QR opens: <b>{esc(preview_url)}</b></p>
        <div style='max-width:260px'>{qr_svg(preview_url)}</div>
        <p class='small'>After saving, scan this QR with a phone on same Wi-Fi. Then open Poster to print the final QR.</p></div>"""
        return self.send_html(self.layout("Admin setup", content, user))

    def admin_users(self, user):
        with db() as con:
            users = con.execute("SELECT * FROM users ORDER BY CASE role WHEN 'super_admin' THEN 0 WHEN 'admin' THEN 1 WHEN 'agent' THEN 2 ELSE 3 END,name").fetchall()
        rows = ""
        for u in users:
            action = "Disable" if u["is_active"] else "Enable"
            manageable = can_manage_account(user, u["role"]) and u["id"] != user["id"]
            controls = ""
            if manageable:
                controls = f"""<form method='post' action='/admin/users/{u['id']}/reset-password'>{self.csrf(user)}
                <input type='password' name='password' placeholder='New temporary password' minlength='8' required>
                <button class='secondary'>Reset password</button></form>
                <form class='inline' method='post' action='/admin/users/{u['id']}/toggle'>{self.csrf(user)}<button class='danger'>{action}</button></form>"""
            elif u["id"] == user["id"]:
                controls = "<span class='small'>You</span>"
            else:
                controls = "<span class='small'>Super admin only</span>"
            rows += f"""<tr><td>{u['id']}</td><td>{esc(u['name'])}<br><span class='small'>{esc(u['username'] or '')}</span></td><td>{esc(u['email'])}</td><td>{esc(u['role'].replace('_',' '))}</td>
            <td>{'Active' if u['is_active'] else 'Disabled'}{' / must change password' if u['must_change_password'] else ''}</td><td>{controls}</td></tr>"""
        allowed_roles = ROLES if user["role"] == "super_admin" else ["agent", "requester"]
        role_opts = "".join(f"<option {'selected' if r=='agent' else ''}>{r}</option>" for r in allowed_roles)
        content = f"""<div class='card'><h1>IT staff and accounts</h1>
        <p>{'Super admin can create, reset and disable agents, admins and other super admins.' if user['role']=='super_admin' else 'Admin can create, reset and disable agents and requesters. Admin and super admin accounts are managed by super admin.'}</p>
        <form method='post' action='/admin/users'>{self.csrf(user)}
        <label>Name</label><input name='name' required><label>Email</label><input name='email' type='email' required>
        <label>Temporary password</label><input name='password' type='password' required minlength='8'>
        <label>Role</label><select name='role'>{role_opts}</select><br><button>Create account</button></form></div>
        <div class='card'><table><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Account controls</th></tr>{rows}</table></div>"""
        return self.send_html(self.layout("IT staff", content, user))

    def admin_categories(self, user):
        with db() as con:
            cats = con.execute("SELECT * FROM categories ORDER BY name").fetchall()
        rows = "".join(f"""<tr><td>{c['id']}</td><td>{esc(c['name'])}</td><td>
          <form class='inline' method='post' action='/admin/categories/{c['id']}/delete'>{self.csrf(user)}<button class='danger'>Delete</button></form></td></tr>""" for c in cats)
        content = f"""<div class='card'><h1>Manage categories</h1><form method='post' action='/admin/categories'>{self.csrf(user)}
        <label>New category</label><input name='name' required><br><button>Add category</button></form></div>
        <div class='card'><p><span class='live-dot'></span>Live view checks for updates every 30 seconds. <button id='refresh-note' class='secondary' style='display:none' onclick='location.reload()'>Refresh now</button></p><table id='ticket-table'><thead><tr><th>ID</th><th>Name</th><th></th></tr>{rows}</table></div>"""
        return self.send_html(self.layout("Categories", content, user))

    def admin_notifications(self, user):
        with db() as con:
            rows_data = con.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 100").fetchall()
        rows = "".join(f"<tr><td>{esc(n['created_at'][:16].replace('T',' '))}</td><td>{esc(n['recipient'])}</td><td>{esc(n['subject'])}</td><td>{esc(n['status'])}</td><td>{esc(n['detail'] or '')}</td></tr>" for n in rows_data)
        smtp = "configured" if os.environ.get("SMTP_HOST") else "not configured, notifications are queued in this log"
        content = f"<div class='card'><h1>Email notifications</h1><p>SMTP is {smtp}. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and SMTP_FROM before starting the server to send real email.</p><table><tr><th>Created UTC</th><th>Recipient</th><th>Subject</th><th>Status</th><th>Detail</th></tr>{rows or '<tr><td colspan=5>No notifications yet.</td></tr>'}</table></div>"
        return self.send_html(self.layout("Email log", content, user))

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            form, files = self.read_form()
        except ValueError as e:
            return self.send_html(f"<div class='error'>{esc(e)}</div>", 413)
        if path == "/login":
            email = form.get("email", "").strip().lower()
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
            hits = [t for t in LOGIN_HITS.get(email, []) if t > cutoff]
            LOGIN_HITS[email] = hits
            if len(hits) >= 10:
                return self.redirect("/login?locked=1")
            with db() as con:
                user = con.execute("SELECT * FROM users WHERE (username=? OR email=?) AND is_active=1", (email, email)).fetchone()
                if not user or not check_password(form.get("password", ""), user["password_hash"]):
                    hits.append(datetime.now(timezone.utc)); LOGIN_HITS[email] = hits
                    return self.redirect("/login?locked=1" if len(hits) >= 10 else "/login?error=1")
                LOGIN_HITS.pop(email, None)
                token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
                expires = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(timespec="seconds")
                con.execute("INSERT INTO sessions(token,user_id,csrf,expires_at) VALUES(?,?,?,?)", (token, user["id"], csrf, expires))
            destination = "/admin/setup" if user["role"] == "super_admin" and user["must_change_password"] else ("/account/password" if user["must_change_password"] else "/")
            return self.redirect(destination, {"Set-Cookie": f"session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800"})
        if path == "/api/smart-fill":
            ip = self.client_address[0]
            if self.rate_limited(SMART_HITS, ip, 20, 1):
                return self.send_json({"error":"Too many Smart Fill requests. Try again shortly."}, 429)
            self.record_hit(SMART_HITS, ip)
            text = form.get("text", "").strip()[:1000]
            if not text: return self.send_json({"error":"text required"}, 400)
            if not SMART_SEMAPHORE.acquire(blocking=False):
                result = smart_fill_rules(text); result["engine"] = "offline rules (Smart Fill busy)"; return self.send_json(result)
            try: return self.send_json(smart_fill(text))
            finally: SMART_SEMAPHORE.release()
        if path in ("/quick", "/track", "/track/reply", "/track/rate"):
            if not self.valid_public_token(form):
                return self.send_html(self.layout("Error", "<div class='error'>Form expired. Go back and try again.</div>"), 400)
            if path == "/quick":
                ip = self.client_address[0]
                hits = [t for t in QUICK_HITS.get(ip, []) if t > datetime.now(timezone.utc) - timedelta(hours=1)]
                if len(hits) >= 20:
                    return self.quick_page({}, "<div class='error'>Too many requests from this device. Please call IT.</div>")
                name = form.get("name", "").strip()
                email = form.get("email", "").strip().lower()
                phone = form.get("phone", "").strip()
                title, desc = form.get("title", "").strip(), form.get("description", "").strip()
                category, priority = form.get("category", ""), form.get("priority", "")
                if not name or not (email or phone) or not title or not desc or priority not in PRIORITIES:
                    return self.quick_page({}, "<div class='error'>Add your name, email or phone, issue title and description.</div>")
                contact = email or phone
                try: self.validate_attachments(files)
                except ValueError as e: return self.quick_page({}, f"<div class='error'>{esc(e)}</div>")
                with db() as con:
                    if not con.execute("SELECT 1 FROM categories WHERE name=?", (category,)).fetchone():
                        return self.quick_page({}, "<div class='error'>Choose a valid category.</div>")
                    existing = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone() if email else None
                    if existing and existing["role"] == "requester":
                        requester_id = existing["id"]
                        con.execute("UPDATE users SET name=? WHERE id=?", (name, requester_id))
                    else:
                        shadow_email = email if email and not existing else f"quick-{uuid.uuid4().hex[:12]}@local.invalid"
                        cur = con.execute("""INSERT INTO users(name,email,password_hash,role,is_active,created_at)
                            VALUES(?,?,?,'requester',0,?)""", (name, shadow_email, hash_password(secrets.token_urlsafe(32)), now()))
                        requester_id = cur.lastrowid
                    created = now()
                    cur = con.execute("""INSERT INTO tickets(title,description,category,priority,status,requester_id,branch,device,
                        contact_phone,requester_contact,source,sla_due_at,created_at,updated_at)
                        VALUES(?,?,?,?, 'Open',?,?,?,?,?,'quick',?,?,?)""",
                        (title, desc, category, priority, requester_id, form.get("branch", "").strip(),
                         form.get("device", "").strip(), phone, contact, sla_due(priority, created), created, created))
                    tid = cur.lastrowid
                    code = f"TKT-{tid:06d}-{secrets.token_hex(3).upper()}"
                    con.execute("UPDATE tickets SET ticket_code=? WHERE id=?", (code, tid))
                hits.append(datetime.now(timezone.utc)); QUICK_HITS[ip] = hits
                try:
                    self.save_attachment(tid, requester_id, files)
                except ValueError as e:
                    return self.quick_page({}, f"<div class='error'>{esc(e)}</div>")
                notify(self.get_ticket(tid), "Ticket created")
                return self.track_page({"code": code, "contact": contact}, *self.find_public_ticket(code, contact),
                    f"<div class='ok'><b>Request sent.</b> Your ticket code is <b>{code}</b>. Keep it with your email or phone to track updates. No account needed.</div>")
            code, contact = form.get("code", ""), form.get("contact", "")
            track_key = f"{self.client_address[0]}:{code.strip().upper()}"
            if self.rate_limited(TRACK_HITS, track_key, 10, 15) or self.rate_limited(TRACK_HITS, self.client_address[0], 30, 15):
                return self.track_page({"code": code, "contact": contact}, message="<div class='error'>Too many tracking attempts. Try again in 15 minutes.</div>")
            ticket, comments = self.find_public_ticket(code, contact)
            if not ticket:
                self.record_hit(TRACK_HITS, track_key); self.record_hit(TRACK_HITS, self.client_address[0])
                return self.track_page({"code": code, "contact": contact}, message="<div class='error'>Ticket not found. Check the code and email or phone.</div>")
            if path == "/track/reply":
                message = form.get("message", "").strip()
                if message:
                    with db() as con:
                        con.execute("INSERT INTO comments(ticket_id,user_id,message,is_internal,created_at) VALUES(?,?,?,0,?)",
                                    (ticket["id"], ticket["requester_id"], message, now()))
                        con.execute("UPDATE tickets SET updated_at=? WHERE id=?", (now(), ticket["id"]))
                ticket, comments = self.find_public_ticket(code, contact)
                return self.track_page({"code": code, "contact": contact}, ticket, comments, "<div class='ok'>Reply sent to IT.</div>")
            if path == "/track/rate":
                try:
                    rating = int(form.get("rating", "0"))
                except ValueError:
                    rating = 0
                if 1 <= rating <= 5 and ticket["status"] in ("Resolved", "Closed"):
                    with db() as con:
                        con.execute("UPDATE tickets SET satisfaction_rating=?,satisfaction_comment=?,updated_at=? WHERE id=?",
                                    (rating, form.get("comment", "").strip(), now(), ticket["id"]))
                ticket, comments = self.find_public_ticket(code, contact)
                return self.track_page({"code": code, "contact": contact}, ticket, comments, "<div class='ok'>Thanks for rating support.</div>")
            return self.track_page({"code": code, "contact": contact}, ticket, comments)
        if path == "/logout":
            c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            if "session" in c:
                with db() as con:
                    con.execute("DELETE FROM sessions WHERE token=?", (c["session"].value,))
            return self.redirect("/login?logged_out=1", {"Set-Cookie": "session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
        user = self.require_user()
        if not user: return
        if not self.check_csrf(user, form): return
        if path == "/tickets":
            title, desc = form.get("title", "").strip(), form.get("description", "").strip()
            category, priority = form.get("category", ""), form.get("priority", "")
            try: self.validate_attachments(files)
            except ValueError as e: return self.send_html(self.layout("Error", f"<div class='error'>{esc(e)}</div>", user), 413)
            with db() as con:
                valid_cat = con.execute("SELECT 1 FROM categories WHERE name=?", (category,)).fetchone()
                if not title or not desc or not valid_cat or priority not in PRIORITIES:
                    return self.send_html(self.layout("Error", "<div class='error'>Complete all ticket fields correctly.</div>", user), 400)
                created = now()
                cur = con.execute("""INSERT INTO tickets(title,description,category,priority,status,requester_id,branch,device,
                                     contact_phone,requester_contact,source,sla_due_at,created_at,updated_at)
                                     VALUES(?,?,?,?, 'Open',?,?,?,?,?,'web',?,?,?)""",
                                     (title, desc, category, priority, user["id"], form.get("branch", "").strip(),
                                      form.get("device", "").strip(), form.get("contact_phone", "").strip(), user["email"],
                                      sla_due(priority, created), created, created))
                tid = cur.lastrowid
                code = f"TKT-{tid:06d}-{secrets.token_hex(3).upper()}"
                con.execute("UPDATE tickets SET ticket_code=? WHERE id=?", (code, tid))
            try:
                self.save_attachment(tid, user["id"], files)
            except ValueError as e:
                return self.send_html(self.layout("Error", f"<div class='error'>{esc(e)}</div>", user), 413)
            notify(self.get_ticket(tid), "Ticket created")
            return self.redirect(f"/ticket/{tid}")
        m = re.fullmatch(r"/ticket/(\d+)/(comment|status|claim|assign|canned|rate)", path)
        if m:
            tid, action = int(m.group(1)), m.group(2)
            ticket = self.get_ticket(tid)
            if not ticket or not self.can_view(user, ticket):
                return self.send_html(self.layout("Forbidden", "<div class='error'>Access denied.</div>", user), 403)
            if action == "comment":
                message = form.get("message", "").strip()
                if not message:
                    return self.send_html(self.layout("Error", "<div class='error'>Comment cannot be empty.</div>", user), 400)
                internal = 1 if form.get("is_internal") and user["role"] in IT_ROLES else 0
                try: self.validate_attachments(files)
                except ValueError as e: return self.send_html(self.layout("Error", f"<div class='error'>{esc(e)}</div>", user), 413)
                with db() as con:
                    con.execute("INSERT INTO comments(ticket_id,user_id,message,is_internal,created_at) VALUES(?,?,?,?,?)",
                                (tid, user["id"], message, internal, now()))
                    if user["role"] in IT_ROLES and not internal and not ticket["first_response_at"]:
                        con.execute("UPDATE tickets SET first_response_at=?,updated_at=? WHERE id=?", (now(), now(), tid))
                    else:
                        con.execute("UPDATE tickets SET updated_at=? WHERE id=?", (now(), tid))
                self.save_attachment(tid, user["id"], files)
                return self.redirect(f"/ticket/{tid}")
            if action == "canned":
                if user["role"] not in IT_ROLES:
                    return self.send_html("Forbidden", 403)
                with db() as con:
                    canned = con.execute("SELECT * FROM canned_responses WHERE id=?", (form.get("canned_id", ""),)).fetchone()
                    if not canned:
                        return self.send_html("Invalid canned response", 400)
                    con.execute("INSERT INTO comments(ticket_id,user_id,message,is_internal,created_at) VALUES(?,?,?,0,?)",
                                (tid, user["id"], canned["body"], now()))
                    con.execute("UPDATE tickets SET first_response_at=COALESCE(first_response_at,?),updated_at=? WHERE id=?", (now(), now(), tid))
                return self.redirect(f"/ticket/{tid}")
            if action == "rate":
                if ticket["requester_id"] != user["id"] or ticket["status"] not in ("Resolved", "Closed"):
                    return self.send_html("Forbidden", 403)
                try:
                    rating = int(form.get("rating", "0"))
                except ValueError:
                    rating = 0
                if 1 <= rating <= 5:
                    with db() as con:
                        con.execute("UPDATE tickets SET satisfaction_rating=?,satisfaction_comment=?,updated_at=? WHERE id=?",
                                    (rating, form.get("comment", "").strip(), now(), tid))
                return self.redirect(f"/ticket/{tid}")
            if action == "claim":
                if user["role"] not in IT_ROLES:
                    return self.send_html("Forbidden", 403)
                with db() as con:
                    con.execute("UPDATE tickets SET agent_id=?,updated_at=? WHERE id=? AND agent_id IS NULL", (user["id"], now(), tid))
                return self.redirect(f"/ticket/{tid}")
            if action == "assign":
                if user["role"] not in ADMIN_ROLES:
                    return self.send_html("Forbidden", 403)
                agent_id = int(form["agent_id"]) if form.get("agent_id") else None
                with db() as con:
                    if agent_id and not con.execute("SELECT 1 FROM users WHERE id=? AND role IN ('agent','admin','super_admin') AND is_active=1", (agent_id,)).fetchone():
                        return self.send_html("Invalid agent", 400)
                    con.execute("UPDATE tickets SET agent_id=?,updated_at=? WHERE id=?", (agent_id, now(), tid))
                return self.redirect(f"/ticket/{tid}")
            if action == "status":
                if user["role"] not in IT_ROLES or (user["role"] == "agent" and ticket["agent_id"] != user["id"]):
                    return self.send_html("Forbidden", 403)
                status = form.get("status", "")
                if status not in STATUSES:
                    return self.send_html("Invalid status", 400)
                resolved = ticket["resolved_at"]
                if status in ("Resolved", "Closed") and not resolved:
                    resolved = now()
                if status in ("Open", "In Progress", "On Hold"):
                    resolved = None
                with db() as con:
                    con.execute("UPDATE tickets SET status=?,resolved_at=?,updated_at=? WHERE id=?", (status, resolved, now(), tid))
                event = "Ticket resolved" if status == "Resolved" else f"Status changed to {status}"
                notify(self.get_ticket(tid), event)
                return self.redirect(f"/ticket/{tid}")
        if path == "/account/password":
            if not check_password(form.get("current", ""), user["password_hash"]) or len(form.get("new", "")) < 8:
                return self.send_html(self.layout("Error", "<div class='error'>Current password wrong or new password too short.</div>", user), 400)
            with db() as con:
                con.execute("UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?", (hash_password(form["new"]), user["id"]))
            return self.redirect("/")
        if path.startswith("/admin/"):
            if user["role"] not in ADMIN_ROLES:
                return self.send_html("Forbidden", 403)

            if path == "/admin/setup":
                if user["role"] != "super_admin":
                    return self.send_html("Super admin only", 403)
                new_password = form.get("new_password", "")
                if user["must_change_password"] and len(new_password) < 8:
                    return self.admin_setup(user, "<p class='error'>Set a new admin password with at least 8 characters.</p>")
                server_ip = form.get("server_ip", "").strip()
                try:
                    ipaddress.ip_address(server_ip)
                except Exception:
                    return self.admin_setup(user, "<p class='error'>Enter a valid server IP address, for example 192.168.1.50.</p>")
                public_url = form.get("public_base_url", "").strip().rstrip("/")
                if public_url and not re.match(r"^https?://[^\s/]+(?::\d+)?(?:/[^\s]*)?$", public_url):
                    return self.admin_setup(user, "<p class='error'>Custom staff URL must start with http:// or https:// and contain no spaces.</p>")
                backup_dir = form.get("backup_dir", "").strip()
                if backup_dir:
                    try:
                        Path(backup_dir).expanduser().mkdir(parents=True, exist_ok=True)
                    except Exception as e:
                        return self.admin_setup(user, f"<p class='error'>Backup folder cannot be created: {esc(e)}</p>")
                with db() as con:
                    if len(new_password) >= 8:
                        con.execute("UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?", (hash_password(new_password), user["id"]))
                    staff_name = form.get("staff_name", "").strip()
                    staff_email = form.get("staff_email", "").strip().lower()
                    staff_password = form.get("staff_password", "")
                    if staff_name and staff_email and len(staff_password) >= 8:
                        if "@" not in staff_email:
                            staff_email = staff_email + "@company.local"
                        con.execute("INSERT OR IGNORE INTO users(name,username,email,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                                    (staff_name, staff_email.split("@")[0], staff_email, hash_password(staff_password), "agent", now()))
                set_setting("server_ip", server_ip)
                set_setting("public_base_url", public_url)
                if backup_dir:
                    set_setting("backup_dir", backup_dir)
                return self.redirect("/")
            if path == "/admin/users":
                name, email, password, role = form.get("name", "").strip(), form.get("email", "").strip().lower(), form.get("password", ""), form.get("role", "")
                if not name or "@" not in email or len(password) < 8 or role not in ROLES or not can_manage_account(user, role):
                    return self.send_html(self.layout("Error", "<div class='error'>Check user details. Password needs 8+ characters.</div>", user), 400)
                try:
                    with db() as con:
                        con.execute("INSERT INTO users(name,username,email,password_hash,role,created_at,must_change_password) VALUES(?,?,?,?,?,?,1)",
                                    (name, email.split("@")[0], email, hash_password(password), role, now()))
                except sqlite3.IntegrityError:
                    return self.send_html(self.layout("Error", "<div class='error'>That email already exists.</div>", user), 400)
                return self.redirect("/admin/users")

            m = re.fullmatch(r"/admin/users/(\d+)/reset-password", path)
            if m:
                uid = int(m.group(1)); password = form.get("password", "")
                with db() as con:
                    target = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
                    if not target or uid == user["id"] or not can_manage_account(user, target["role"]) or len(password) < 8:
                        return self.send_html(self.layout("Error", "<div class='error'>You cannot reset that account, or password is too short.</div>", user), 403)
                    con.execute("UPDATE users SET password_hash=?,must_change_password=1,is_active=1 WHERE id=?", (hash_password(password), uid))
                    con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
                return self.redirect("/admin/users")
            m = re.fullmatch(r"/admin/users/(\d+)/toggle", path)
            if m:
                uid = int(m.group(1))
                with db() as con:
                    target = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
                    if target and uid != user["id"] and can_manage_account(user, target["role"]):
                        con.execute("UPDATE users SET is_active=1-is_active WHERE id=?", (uid,))
                        con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
                return self.redirect("/admin/users")
            if path == "/admin/categories":
                name = form.get("name", "").strip().lower()
                if name:
                    with db() as con:
                        con.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (name,))
                return self.redirect("/admin/categories")
            if path == "/admin/kb":
                title, body = form.get("title", "").strip(), form.get("body", "").strip()
                if title and body:
                    with db() as con:
                        con.execute("INSERT INTO kb_articles(title,body,category,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                                    (title, body, form.get("category", "").strip(), user["id"], now(), now()))
                return self.redirect("/admin/kb")
            m = re.fullmatch(r"/admin/kb/(\d+)/delete", path)
            if m:
                with db() as con:
                    con.execute("DELETE FROM kb_articles WHERE id=?", (int(m.group(1)),))
                return self.redirect("/admin/kb")
            if path == "/admin/canned":
                title, body = form.get("title", "").strip(), form.get("body", "").strip()
                if title and body:
                    with db() as con:
                        con.execute("INSERT INTO canned_responses(title,body,created_at) VALUES(?,?,?)", (title, body, now()))
                return self.redirect("/admin/kb")
            m = re.fullmatch(r"/admin/categories/(\d+)/delete", path)
            if m:
                with db() as con:
                    con.execute("DELETE FROM categories WHERE id=?", (int(m.group(1)),))
                return self.redirect("/admin/categories")
        return self.send_html("Not found", 404)

if __name__ == "__main__":
    init_db()
    threading.Thread(target=warm_llm, daemon=True).start()
    threading.Thread(target=backup_scheduler, daemon=True).start()
    threading.Thread(target=health_monitor, daemon=True).start()
    print(f"IT Ticketing System running at http://localhost:{PORT}")
    print("IT admin login: admin / admin")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
