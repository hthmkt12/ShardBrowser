"""Local CSV adapter for the comment/URL driver.

Pure file I/O: no cloud, no credentials, no overwrite of existing rows.
"""

import csv
from pathlib import Path

INPUT_COLUMNS = ["Profile", "Url_video", "Trạng thái"]
OUTPUT_COLUMNS = ["Url_video", "Handle", "Comment", "Trạng thái"]
DONE = ("OK", "Lỗi")


def load_rows(path):
    """Read the input CSV, requiring the exact three-column header."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = [str(h or "").strip() for h in (reader.fieldnames or [])]
        missing = [c for c in INPUT_COLUMNS if c not in header]
        if missing:
            raise SystemExit(f"input missing columns {missing}; need {INPUT_COLUMNS}")
        return [dict(row) for row in reader]


def pending(rows, limit=1):
    """Yield (0-based index, row), skipping rows already OK / Lỗi."""
    taken = 0
    for i, row in enumerate(rows):
        if str(row.get("Trạng thái") or "").strip() in DONE:
            continue
        yield i, row
        taken += 1
        if taken >= limit:
            break


def _read_output(path):
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def result_key(row):
    """Dedupe key quoted from the scout: Url_video|Handle|Comment."""
    return "|".join(str(row.get(c) or "") for c in OUTPUT_COLUMNS[:3])


def append_result(path, new_rows):
    """Append only unseen keys; never rewrite or delete existing rows.

    Returns the number of rows actually appended.
    """
    existing = _read_output(path)
    seen = {result_key(row) for row in existing}
    add = []
    for row in new_rows:
        key = result_key(row)
        if key in seen:
            continue
        seen.add(key)
        add.append({c: str(row.get(c) or "") for c in OUTPUT_COLUMNS})
    if not add:
        return 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        if not existing:
            writer.writeheader()
        writer.writerows(add)
    return len(add)
