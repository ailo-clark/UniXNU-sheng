#!/usr/bin/env python3
"""Constrain the dual-boot image's UFS root and Data store to the measured unixnu partition."""

import hashlib
from pathlib import Path
import tomllib


DEVICE = Path(__file__).resolve().parents[1]
FIRST_LBA = 67767040
LAST_LBA = 128584447
LBA_BYTES = 4096
BASE_HEADER_BLOB = "82851d629597231f6f6bedfe76f8be6c8b97c104"


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise SystemExit(f"Unexpected RootLayout source at {before!r}")
    return source.replace(before, after, 1)


def main():
    board = tomllib.loads((DEVICE / "board.toml").read_text(encoding="utf-8"))
    partition = board["userdata"]
    measured = (partition["first_lba"], partition["last_lba"], partition["lba_bytes"])
    if board["board"]["name"] != "sheng" or measured != (FIRST_LBA, LAST_LBA, LBA_BYTES):
        raise SystemExit("The deployment board does not describe the measured 232 GiB unixnu partition")

    header = DEVICE / "drivers" / "ShengUfs" / "RootLayout.h"
    original = header.read_bytes()
    blob_id = hashlib.sha1(f"blob {len(original)}\0".encode("ascii") + original).hexdigest()
    if blob_id != BASE_HEADER_BLOB:
        raise SystemExit("ShengUfs RootLayout differs from the reviewed, pinned source")

    source = original.decode("utf-8")
    source = replace_once(source, 'partition named "userdata"', 'partition named "unixnu"')
    source = replace_once(source, 'static const char wanted[] = "userdata";',
                          'static const char wanted[] = "unixnu";')
    source = replace_once(source, '    if (match) {\n      if (found) {',
                          f'''    if (match) {{
      if (entryFirst != {FIRST_LBA}ULL || entryLast != {LAST_LBA}ULL) {{
        *why = "unixnu GPT extent mismatch";
        return false;
      }}
      if (found) {{''')
    source = replace_once(source, '"duplicate userdata partition"', '"duplicate unixnu partition"')
    source = replace_once(source, '"no userdata partition"', '"no unixnu partition"')
    source = replace_once(source, '"userdata first block read"', '"unixnu first block read"')
    header.write_bytes(source.encode("utf-8"))
    print(f"ShengUfs root target: LUN 0 unixnu, 4 KiB LBA {FIRST_LBA}..{LAST_LBA}")


if __name__ == "__main__":
    main()
