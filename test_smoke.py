import http.cookiejar, os, re, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = "18081"
BASE = f"http://127.0.0.1:{PORT}"

def check(name, condition):
    print(("PASS" if condition else "FAIL"), name)
    assert condition, name

def csrf(html):
    m = re.search(r"name='csrf' value='([^']+)'|name=\"csrf\" value=\"([^\"]+)\"", html)
    assert m, "csrf token not found"
    return m.group(1) or m.group(2)

with tempfile.TemporaryDirectory() as tmp:
    env = os.environ.copy()
    env.update({"HOST":"127.0.0.1","PORT":PORT,"DATA_DIR":str(Path(tmp)/"data"),"OLLAMA_URL":"http://127.0.0.1:9","BACKUP_DIR":str(Path(tmp)/"backups")})
    proc = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        def req(path, data=None):
            body = urllib.parse.urlencode(data).encode() if data is not None else None
            with opener.open(BASE + path, data=body, timeout=5) as r:
                return r.geturl(), r.read().decode()
        html = None
        for _ in range(50):
            if proc.poll() is not None:
                break
            try:
                url, html = req("/health"); break
            except Exception:
                time.sleep(0.2)
        if html is None:
            raise RuntimeError("Server did not become ready. Check application output.")
        check("health", '"status": "ok"' in html)
        try:
            req("/api/smart-fill?text=laptop%20screen%20off")
            check("GET Smart Fill rejected", False)
        except urllib.error.HTTPError as e:
            check("GET Smart Fill rejected", e.code == 405)
        sys.path.insert(0, str(ROOT))
        import app as ticketing_app
        check("CSV LF sanitized", ticketing_app.Handler.csv_safe(object(), "\n=SUM(A1:A2)").startswith("'"))
        try:
            ticketing_app.Handler.validate_attachments(object(), [{"filename":"fake.png","data":b"not a png","content_type":"image/png"}])
            check("attachment signature rejected", False)
        except ValueError:
            check("attachment signature rejected", True)
        url, html = req("/login", {"email":"admin","password":"admin"})
        check("admin login", "/admin/setup" in url or "Admin setup" in html)
        url2, html2 = req("/admin/users")
        check("password change enforced", "Admin setup" in html2 or "/admin/setup" in url2)
        token = csrf(html)
        url, html = req("/admin/setup", {"csrf":token,"new_password":"SmokeTest123","server_ip":"127.0.0.1","public_base_url":"","backup_dir":str(Path(tmp)/"backups"),"staff_name":"","staff_email":"","staff_password":""})
        check("setup complete", "Dashboard" in html or "All tickets" in html)
        url, html = req("/tickets/new")
        token = csrf(html)
        url, html = req("/tickets", {"csrf":token,"title":"Smoke test ticket","description":"My laptop will not start.","branch":"Office","device":"Laptop","contact_phone":"","category":"hardware","priority":"high"})
        check("ticket created", "Smoke test ticket" in html)
        m = re.search(r"/ticket/(\d+)", url + html)
        assert m, "ticket id not found"
        tid = m.group(1)
        url, html = req(f"/ticket/{tid}")
        token = csrf(html)
        url, html = req(f"/ticket/{tid}/status", {"csrf":token,"status":"In Progress"})
        check("status changed", "In Progress" in html)
        url, html = req("/logout", {"csrf":token})
        check("logout", "logged out" in html.lower())
        backup_env = env.copy()
        out = subprocess.check_output([sys.executable, "backup.py", str(Path(tmp)/"manual-backups")], cwd=ROOT, env=backup_env, text=True)
        backups = list((Path(tmp)/"manual-backups").glob("ticketing-data-*.zip"))
        check("manual backup created", bool(backups) and "Backup saved" in out)
        restore_dir = Path(tmp)/"restore"
        restore_dir.mkdir()
        with zipfile.ZipFile(backups[0]) as z:
            check("backup contains database", "ticketing.db" in z.namelist())
            z.extractall(restore_dir)
        con = sqlite3.connect(restore_dir/"ticketing.db")
        try:
            row = con.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()
            check("restore preserves admin credential", bool(row and row[0]))
            count = con.execute("SELECT COUNT(*) FROM tickets WHERE title='Smoke test ticket'").fetchone()[0]
            check("restore preserves ticket", count == 1)
        finally:
            con.close()
        print("SMOKE TEST PASS")
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill()
