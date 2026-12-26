"""M1.3, M1.4 - reading the evidence folder without changing it (FR-3.1, 4.1, 4.2, 12.6)."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.services.evidence import Found, folder_problem, scan_folder

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MANIFEST = [
    f
    for f in json.loads((DATA / "truth" / "manifest.json").read_text(encoding="utf-8"))["files"]
    if f["case"] == "A"
]
WATCH: dict[str, Any] = {"folder": None, "touched": []}
CHANGING = {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.utime", "os.chmod", "os.truncate", "os.link",
            "os.symlink", "shutil.move", "shutil.rmtree"}  # fmt: skip


def _hook(event: str, args: tuple[Any, ...]) -> None:
    folder = WATCH["folder"]
    if folder is None or (event != "open" and event not in CHANGING):
        return
    if not any(isinstance(a, str | os.PathLike) and folder in str(a) for a in args):
        return
    if event == "open":
        mode, flags = args[1] or "", args[2] or 0
        writing = set(mode) & set("wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
        if not writing:
            return
    WATCH["touched"].append(event)


sys.addaudithook(_hook)


@pytest.fixture
def case_a(tmp_path: Path) -> Path:
    return Path(shutil.copytree(DATA / "case_A", tmp_path / "ஆதாரம் case A"))


@pytest.fixture
def watched(case_a: Path) -> Iterator[Path]:
    WATCH.update(folder=case_a.name, touched=[])
    yield case_a
    WATCH["folder"] = None


def snapshot(folder: Path) -> dict[str, tuple[int, int, str]]:
    return {
        str(f.relative_to(folder)): (
            f.stat().st_size,
            f.stat().st_mtime_ns,
            hashlib.sha256(f.read_bytes()).hexdigest(),
        )
        for f in folder.rglob("*")
        if f.is_file()
    }


def by_name(found: list[Found]) -> dict[str, Found]:
    return {f.rel_path: f for f in found}


def test_hashes_and_sizes_equal_the_manifest(case_a: Path) -> None:
    found = by_name(list(scan_folder(case_a)))
    assert set(found) == {f["file"] for f in MANIFEST}
    for f in MANIFEST:
        assert (found[f["file"]].sha256, found[f["file"]].size) == (f["sha256"], f["bytes"])


def test_nothing_in_the_evidence_folder_is_written(watched: Path) -> None:
    before = snapshot(watched)
    assert len(list(scan_folder(watched))) == len(MANIFEST)
    assert WATCH["touched"] == []
    assert snapshot(watched) == before
    (watched / "tool.bin").open("r+b").close()  # the watcher itself works
    assert WATCH["touched"] == ["open"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows permissions")
def test_read_only_folder_works(case_a: Path) -> None:
    def icacls(*args: str) -> None:
        subprocess.run(["icacls", str(case_a), *args], check=True, capture_output=True)

    icacls("/inheritance:r", "/grant", "*S-1-1-0:(OI)(CI)(RX)")
    try:
        with pytest.raises(PermissionError):
            (case_a / "new.txt").write_text("x")
        found = by_name(list(scan_folder(case_a)))
    finally:
        icacls("/reset", "/T")
    assert {f["file"]: f["sha256"] for f in MANIFEST} == {k: v.sha256 for k, v in found.items()}


def test_subfolders_long_and_tamil_names(tmp_path: Path) -> None:
    deep = tmp_path / "வங்கி"
    for _ in range(6):
        deep = deep / ("long folder name " * 3).strip()
    os.makedirs("\\\\?\\" + str(deep) if sys.platform == "win32" else deep)
    name = "\\\\?\\" + str(deep / "குறிப்பு.txt") if sys.platform == "win32" else str(deep / "குறிப்பு.txt")
    Path(name).write_text("hello there", encoding="utf-8")
    (one,) = scan_folder(tmp_path)
    assert one.status == "ready"
    assert one.rel_path.startswith("வங்கி/long folder")
    assert one.rel_path.endswith("/குறிப்பு.txt")


def test_excluded_folder_never_appears(case_a: Path) -> None:
    out = case_a / "outputs"
    out.mkdir()
    (out / "report_v1.txt").write_text("generated")
    assert not [f for f in scan_folder(case_a, exclude=[out]) if "report" in f.rel_path]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sharing rules")
def test_one_file_in_use_does_not_stop_the_rest(case_a: Path) -> None:
    import ctypes

    k = ctypes.windll.kernel32
    k.CreateFileW.restype = ctypes.c_void_p
    handle = k.CreateFileW(str(case_a / "bank_A.csv"), 0x80000000, 0, None, 3, 0, None)  # no sharing
    try:
        found = by_name(list(scan_folder(case_a)))
    finally:
        k.CloseHandle(ctypes.c_void_p(handle))
    bad = found["bank_A.csv"]
    assert (bad.status, bad.reason, bad.sha256) == ("unreadable", "in_use_or_no_permission", None)
    assert len(found) == len(MANIFEST)
    assert found["cdr_alpha.csv"].status == "ready"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junctions")
def test_links_out_of_the_folder_are_not_followed(case_a: Path, tmp_path: Path) -> None:
    outside = tmp_path / "private"
    outside.mkdir()
    (outside / "secret.txt").write_text("not evidence")
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(case_a / "link"), str(outside)], check=True, capture_output=True
    )
    found = by_name(list(scan_folder(case_a)))
    assert (found["link"].status, found["link"].reason) == ("unsupported", "link_not_followed")
    assert not any("secret" in name for name in found)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junctions")
def test_a_link_cannot_lead_to_another_place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A link on a pen drive could point to a network share, so none is followed, not even to look."""
    (tmp_path / "real" / "sub").mkdir(parents=True)
    link = tmp_path / "link"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(tmp_path / "real")], check=True, capture_output=True
    )
    monkeypatch.setattr(Path, "is_dir", lambda *a: pytest.fail("followed the link"))
    monkeypatch.setattr(Path, "resolve", lambda *a: pytest.fail("followed the link"))
    assert folder_problem(str(link), tmp_path / "app") == "folder_is_link"
    assert folder_problem(str(link / "sub"), tmp_path / "app") == "folder_is_link"


def test_which_folders_can_be_chosen(tmp_path: Path) -> None:
    app = tmp_path / "InvestigationAI"
    (app / "outputs").mkdir(parents=True)
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    assert folder_problem(str(evidence), app) is None
    assert folder_problem(str(tmp_path / "missing"), app) == "folder_not_found"
    assert folder_problem("evidence", app) == "folder_not_found"
    assert folder_problem(str(app / "outputs"), app) == "folder_overlaps_app"
    assert folder_problem(str(tmp_path), app) == "folder_overlaps_app"


@pytest.mark.parametrize(
    "path", [r"\\server\share\case", "//server/share", r"\\?\UNC\server\share", r"\\.\C:"]
)
def test_network_folders_are_refused_without_touching_them(
    path: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even looking at a network path would be an outbound connection (FR-14.2)."""
    for name in ("exists", "is_dir", "resolve", "stat"):
        monkeypatch.setattr(Path, name, lambda *a, **k: pytest.fail("touched the network"))
    assert folder_problem(path, tmp_path) == "folder_not_local"
