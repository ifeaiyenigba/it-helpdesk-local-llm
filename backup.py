#!/usr/bin/env python3
"""Manual backup using SQLite online backup API."""
import os, sqlite3, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path
BASE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE / "data")).expanduser()
if not (DATA_DIR / "ticketing.db").exists() and (BASE / "ticketing.db").exists():
    DATA_DIR = BASE
target_dir = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else (Path("D:/ITTicketingBackups") if Path("D:/").exists() else BASE / "backups")
target_dir.mkdir(parents=True, exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
snapshot = target_dir / f".snapshot-{stamp}.db"
target = target_dir / f"ticketing-data-{stamp}.zip"
src = sqlite3.connect(f"file:{DATA_DIR / 'ticketing.db'}?mode=ro", uri=True)
dst = sqlite3.connect(snapshot)
try:
    src.backup(dst)
    result = dst.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise RuntimeError(f"Backup integrity check failed: {result}")
finally:
    dst.close(); src.close()
try:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(snapshot, "ticketing.db")
        marker = DATA_DIR / ".admin-credentials-v1.9"
        if marker.exists(): z.write(marker, marker.name)
        attach = DATA_DIR / "attachments"
        if attach.exists():
            for p in attach.rglob("*"):
                if p.is_file(): z.write(p, p.relative_to(DATA_DIR))
        z.writestr("backup-info.txt", f"Created {datetime.now(timezone.utc).isoformat()} UTC\nReason: manual backup\n")
finally:
    snapshot.unlink(missing_ok=True)
print(f"Backup saved to {target}")
