#!/usr/bin/env python3
"""Unpack a GTA SA VER2 .img archive into a folder (ModLoader reads <name>.img/ folders like archives).

Every entry is checked before anything is written: names must be plain file names (no folders, no "..",
no control characters) and every payload must lie inside the archive. Later duplicates win, as in the game.
usage: img_unpack.py <archive.img> <out_dir>"""
import os
import struct
import sys

SECTOR = 2048


def read_entries(f, src):
    """The archive's (name, offset, size) list, or SystemExit with a reason."""
    archive_size = os.fstat(f.fileno()).st_size
    head = f.read(8)
    if len(head) != 8:
        sys.exit(f"{src}: too short to be an img")
    magic, n = struct.unpack("<4sI", head)
    if magic != b"VER2":
        sys.exit(f"{src}: not a VER2 img ({magic!r})")
    table = f.read(32 * n) if 8 + 32 * n <= archive_size else b""
    if len(table) != 32 * n:
        sys.exit(f"{src}: truncated directory table ({n} entries)")
    entries = []
    for off, stream_sz, arch_sz, raw in struct.iter_unpack("<IHH24s", table):
        name = raw.split(b"\0", 1)[0].decode("latin1")
        if name in ("", ".", "..") or any(c in '/\\:' or ord(c) < 32 for c in name):
            sys.exit(f"{src}: unsafe entry name {name!r}")
        size = (arch_sz or stream_sz) * SECTOR
        if off * SECTOR + size > archive_size:
            sys.exit(f"{src}: short read for {name}")
        entries.append((name, off * SECTOR, size))
    return entries


def unpack(src, out):
    with open(src, "rb") as f:
        entries = read_entries(f, src)
        os.makedirs(out, exist_ok=True)
        for name in {name for name, _, _ in entries}:
            if os.path.islink(os.path.join(out, name)):
                sys.exit(f"{out}: refusing to write through the symlink {name}")
        seen = set()
        for name, offset, size in entries:
            f.seek(offset)
            data = f.read(size)
            key = name.lower()
            if key in seen:  # later duplicates win in the game, keep the same rule
                print(f"duplicate {name}, later entry kept")
            seen.add(key)
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(os.path.join(out, name), flags, 0o644), "wb") as o:
                o.write(data)
    print(f"{src}: {len(entries)} entries -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    unpack(sys.argv[1], sys.argv[2])
