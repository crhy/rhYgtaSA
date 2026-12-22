"""img_unpack.py never writes outside the chosen folder (#2)."""
import struct
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "tools" / "img_unpack.py"


def make_img(path, entries, count=None):
    """entries: (name, payload); the payloads start at the first sector after the table."""
    sector = (8 + 32 * len(entries) + 2047) // 2048
    table, body = b"", b""
    for name, data in entries:
        data = data.ljust(-(-len(data) // 2048) * 2048, b"\0")
        table += struct.pack("<IHH24s", sector + len(body) // 2048, len(data) // 2048, 0, name)
        body += data
    head = struct.pack("<4sI", b"VER2", len(entries) if count is None else count) + table
    path.write_bytes(head.ljust(sector * 2048, b"\0") + body)
    return path


def run(img, out):
    return subprocess.run([sys.executable, str(TOOL), str(img), str(out)], capture_output=True, text=True)


@pytest.mark.parametrize("name", [b"../escaped.bin", b"/tmp/escaped.bin", b"a/b.dff", b"..\\x.dff", b"C:x.dff", b"..", b".", b""])
def test_unsafe_names_are_refused_before_anything_is_written(tmp_path, name):
    img = make_img(tmp_path / "a.img", [(b"good.dff", b"g"), (name, b"evil")])
    result = run(img, tmp_path / "out")
    assert result.returncode != 0 and "unsafe entry name" in result.stderr
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["a.img"]


def test_symlinked_destination_is_refused(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.dff").symlink_to(victim)
    assert run(make_img(tmp_path / "a.img", [(b"x.dff", b"evil")]), tmp_path / "out").returncode != 0
    assert victim.read_text() == "keep"


def test_truncated_table_and_payload_are_refused(tmp_path):
    assert run(make_img(tmp_path / "t.img", [(b"x.dff", b"d")], count=9999), tmp_path / "o1").returncode != 0
    img = make_img(tmp_path / "p.img", [(b"x.dff", b"d" * 5000)])
    img.write_bytes(img.read_bytes()[:-2048])
    assert run(img, tmp_path / "o2").returncode != 0
    assert not (tmp_path / "o1").exists() and not (tmp_path / "o2").exists()


def test_valid_archive_round_trips_and_later_duplicates_win(tmp_path):
    img = make_img(tmp_path / "a.img", [(b"a.dff", b"one"), (b"b.txd", b"two" * 1000), (b"a.dff", b"three")])
    result = run(img, tmp_path / "out")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out" / "a.dff").read_bytes().rstrip(b"\0") == b"three"
    assert (tmp_path / "out" / "b.txd").read_bytes().rstrip(b"\0") == b"two" * 1000
