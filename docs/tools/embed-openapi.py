#!/usr/bin/env python3
"""Nhúng nội dung openapi.yaml vào 04-api-contract.md, giữa các marker BEGIN/END.

File .yaml là nguồn chuẩn; bản nhúng trong .md chỉ để đọc. Script này bảo đảm hai bản
không bao giờ lệch nhau — chạy lại sau mỗi lần sửa contract.

Cách dùng (từ thư mục docs/):
    python3 tools/embed-openapi.py           # ghi đè bản nhúng
    python3 tools/embed-openapi.py --check   # chỉ kiểm tra, dùng trong CI
"""
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent
TARGET = DOCS / "04-api-contract.md"
SPEC = "openapi/openapi.yaml"

BEGIN = f"<!-- BEGIN:{SPEC} -->"
END = f"<!-- END:{SPEC} -->"


def build_block() -> str:
    spec_text = (DOCS / SPEC).read_text(encoding="utf-8").rstrip("\n")
    return f"{BEGIN}\n\n```yaml\n{spec_text}\n```\n\n{END}"


def main() -> int:
    check_only = "--check" in sys.argv

    doc = TARGET.read_text(encoding="utf-8")
    start = doc.find(BEGIN)
    end = doc.find(END)
    if start == -1 or end == -1:
        print(f"LỖI: không tìm thấy marker {BEGIN} / {END} trong {TARGET.name}")
        return 2

    current = doc[start : end + len(END)]
    expected = build_block()

    if current == expected:
        print(f"OK: bản nhúng trong {TARGET.name} đã khớp với {SPEC}")
        return 0

    if check_only:
        print(
            f"LỆCH: bản nhúng trong {TARGET.name} không khớp với {SPEC}.\n"
            f"      Chạy `python3 tools/embed-openapi.py` để đồng bộ."
        )
        return 1

    TARGET.write_text(doc[:start] + expected + doc[end + len(END) :], encoding="utf-8")
    lines = expected.count("\n") + 1
    print(f"Đã cập nhật bản nhúng trong {TARGET.name} ({lines} dòng từ {SPEC})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
