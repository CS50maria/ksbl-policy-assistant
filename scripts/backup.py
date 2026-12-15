"""
Save a copy of data/ (users, chats, logs, policy files, vector database)
as one zip in backups/. The newest KEEP backups are kept.

Run from the project root, with the backend running or stopped:
    python -m scripts.backup

To restore: stop the backend, rename the current data/ folder, and extract
the zip in the project root.

Backups contain personal data. They are git-ignored: don't share them.
"""

import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
BACKUP_DIR = ROOT / "backups"
KEEP = 10

DATABASE_SUFFIXES = {".db", ".sqlite3"}
# SQLite's own temporary files; their content is in the database copy
SKIP_ENDINGS = ("-journal", "-wal", "-shm")


def copy_database(source, target):
    """SQLite's backup gives a complete copy even while the app is writing."""

    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def main():

    if not DATA_DIR.is_dir():
        raise SystemExit("Nothing to back up: there is no data/ folder.")

    BACKUP_DIR.mkdir(exist_ok=True)
    target = BACKUP_DIR / f"data_{datetime.now():%Y%m%d_%H%M%S}.zip"
    partial = target.with_suffix(".partial")

    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(DATA_DIR.rglob("*")):

                if not path.is_file() or path.name.endswith(SKIP_ENDINGS):
                    continue

                source = path

                if path.suffix in DATABASE_SUFFIXES:
                    source = Path(temp) / path.name
                    copy_database(path, source)

                archive.write(source, path.relative_to(ROOT))

    # Only a finished backup gets the .zip name
    partial.rename(target)

    for old in sorted(BACKUP_DIR.glob("data_*.zip"))[:-KEEP]:
        old.unlink()

    print(f"Saved {target.relative_to(ROOT)} ({target.stat().st_size / 1_000_000:.1f} MB)")


if __name__ == "__main__":
    main()
