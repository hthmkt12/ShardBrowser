"""Local CSV/XLSX adapter for the 8-column upload-cart-music sheet.

Replaces the GemLogin google-sheets get/update nodes and their JSON cache:
no spreadsheet ID, service credential, machine serial or cache path is stored.
"""
import csv
from pathlib import Path

COLUMNS = ["Profile", "Nội dung", "Tên video", "Thêm nhạc", "ID sản phẩm",
           "Ngày_tháng_năm", "Giờ_phút", "Trạng thái"]
DONE = ("OK", "Lỗi time", "Chưa xác minh")


def load_rows(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        ws = load_workbook(path).active
        it = ws.iter_rows(values_only=True)
        head = [str(c or "") for c in next(it)]
        return [dict(zip(head, ["" if v is None else v for v in row]))
                for row in it if any(v not in (None, "") for v in row)]
    raise SystemExit(f"unsupported sheet: {path}")


def save_status(path, index, status):
    """Write ONLY Trạng thái. Caller must have passed both publish flags."""
    if status not in DONE:
        raise ValueError(f"refusing to write {status!r}; expected OK / Lỗi time / Chưa xác minh")
    if path.suffix.lower() == ".csv":
        rows = load_rows(path)
        rows[index]["Trạng thái"] = status
        extra = [c for c in rows[0] if c not in COLUMNS] if rows else []
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS + extra)
            w.writeheader()
            w.writerows(rows)
        return
    from openpyxl import load_workbook
    wb = load_workbook(path)
    wb.active.cell(row=index + 2, column=COLUMNS.index("Trạng thái") + 1, value=status)
    wb.save(path)


def pending(rows, row=None, limit=2):
    """Yield (0-based index, row), skipping completed rows and uncertain publish attempts."""
    if row is not None:
        if not 1 <= row <= len(rows):
            raise SystemExit(f"--row {row} out of range (1..{len(rows)})")
        if str(rows[row - 1].get("Trạng thái") or "").strip() in DONE:
            raise SystemExit(f"row {row} already has a final status")
        yield row - 1, rows[row - 1]
        return
    taken = 0
    for i, r in enumerate(rows):
        if str(r.get("Trạng thái") or "").strip() in DONE:
            continue
        yield i, r
        taken += 1
        if taken >= limit:
            break


def video_file(sheet, name, folder_video):
    """Append .mp4 (GemLogin 8a1wpq3), then resolve against folder/sheet dir."""
    name = str(name or "").strip()
    if not name:
        raise SystemExit("Tên video is empty")
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    path = Path(name).expanduser()
    if not path.is_absolute():
        base = Path(folder_video).expanduser() if folder_video else sheet.parent
        path = (base / path).resolve()
    return path
