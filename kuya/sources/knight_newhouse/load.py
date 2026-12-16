"""Knight-Newhouse bronze loader (manual import).

KN raw data is registration-gated and non-commercially licensed, so there is no
automated fetch. This registers a user-provided KN export that has been placed
in data/bronze/knight_newhouse/ into the source manifest (sha256 + provenance).

Usage:
    # 1) register & export at knightnewhousedata.org, save the file under
    #    data/bronze/knight_newhouse/
    # 2) python -m kuya.sources.knight_newhouse.load path/to/export.csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from kuya.config import BRONZE_DIR

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SOURCE = "knight_newhouse"
OUT_DIR = BRONZE_DIR / SOURCE
MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def register(path: str | Path, note: str = "") -> dict:
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(src)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / src.name
    if dest.resolve() != src.resolve():
        shutil.copy2(src, dest)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    rec = {
        "file_name": dest.name, "source": SOURCE,
        "registered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "size_bytes": dest.stat().st_size, "sha256": _sha256(dest),
        "note": note,
        "provenance": "Knight-Newhouse College Athletics Database (manual export; credit required)",
    }
    manifest[dest.name] = rec
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    logger.info(f"Registered {dest.name} ({rec['size_bytes']:,} bytes, sha256={rec['sha256'][:12]}…)")
    return rec


def main() -> None:
    p = argparse.ArgumentParser(description="Register a manual Knight-Newhouse export (bronze)")
    p.add_argument("path", help="Path to the KN export file (CSV/XLSX)")
    p.add_argument("--note", default="")
    args = p.parse_args()
    register(args.path, note=args.note)


if __name__ == "__main__":
    main()
