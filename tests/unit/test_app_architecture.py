"""Unit tests for application-layer architecture, shared inspection, lazy imports, and release exclusions (A1-A4)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from tests.fixtures.archive_builder import create_multi_part_zip, create_simple_zip
from tests.unit.test_store_recovery import make_set
from zeroextract.app import inspect_archive, run_preflight
from zeroextract.cli.gui import _inspect_archive_entries, run_gui_preflight
from zeroextract.formats import rar_store
from zeroextract.formats.multi_volume import MultiVolumeStreamer
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.safety.preverify import PreflightShield, run_preflight as compat_run_preflight

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_preflight_compatibility_and_shared_inspection_single_and_multipart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preview and preflight share recognition across single ZIP, multipart ZIP, and resume manifests (A1, A2)."""
    monkeypatch.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 100 * 1024 * 1024)
    # 1. Single-volume ZIP
    zp = tmp_path / "single.zip"
    create_simple_zip(zp, {"alpha.txt": b"A" * 100, "sub/beta.bin": b"B" * 200})
    insp_single = inspect_archive(zp)
    gui_items, gui_vols = _inspect_archive_entries(str(zp))
    rep_app = run_preflight(zp, output_dir=tmp_path / "out_single")
    rep_compat = compat_run_preflight(zp, output_dir=tmp_path / "out_single")
    rep_shield = PreflightShield().inspect(zp, output_dir=tmp_path / "out_single")

    assert insp_single.kind == "zip"
    assert len(gui_items) == 2
    assert [e.name for e in gui_items] == [e.name for e in insp_single.entries]
    assert gui_vols == insp_single.volumes == rep_app.volumes
    assert rep_app.to_dict() == rep_compat.to_dict() == rep_shield.to_dict() == run_gui_preflight(
        str(zp), output_dir=str(tmp_path / "out_single")
    ).to_dict()

    # 2. Multipart ZIP
    mvols = create_multi_part_zip(
        tmp_path / "mp.zip",
        {"parted.bin": b"MULTIPART_ZIP_DATA_" * 1000},
        max_volume_size=4096,
        split_format="pkware",
        compression=zipfile.ZIP_STORED,
    )
    insp_mp = inspect_archive(mvols[0])
    gui_mp_items, gui_mp_vols = _inspect_archive_entries(str(mvols[-1]))
    rep_mp = run_preflight(mvols[-1], output_dir=tmp_path / "out_mp", min_headroom=0)
    assert insp_mp.kind == "multipart_zip"
    assert rep_mp.strategy == "multipart_zip"
    assert len(gui_mp_items) == 1
    assert gui_mp_items[0].name == "parted.bin"
    assert gui_mp_vols == rep_mp.volumes

    # 3. Multipart ZIP resume sidecar after .z01 is unlinked
    out_mp_res = tmp_path / "out_mp_res"
    plan_info = MultiVolumeStreamer(mvols[0]).inspect_zip_plan(out_mp_res)
    zip_sc = plan_info["journal_path"]
    rar_store.stage_manifest(zip_sc, plan_info["state"])
    # Mark unlink_intent and unlink first volume only if already allowed or simulate state
    mvols[0].unlink()
    insp_mp_res = inspect_archive(mvols[-1])
    gui_res_items, gui_res_vols = _inspect_archive_entries(str(mvols[-1]))
    assert insp_mp_res.kind == "multipart_zip_resume"
    assert insp_mp_res.is_resume is True
    assert [e.name for e in gui_res_items] == ["parted.bin"]
    assert len(gui_res_vols) == len(mvols)

    # 4. RAR4 Store resume manifest after part01 is deleted
    rar_case_dir = tmp_path / "rar_case"
    rar_case_dir.mkdir()
    rar_vols = make_set(rar_case_dir, b"R" * (256 * 1024), parts=2, stem="pack")
    rar_out = rar_vols[0].parent / "out_rar"
    rar_sc = rar_store.sidecar(rar_vols[0])
    rar_state = rar_store.plan(rar_vols, rar_out, rar_sc)
    rar_state["unlink_intent"] = [0]
    rar_store.stage_manifest(rar_sc, rar_state)
    rar_vols[0].unlink()

    insp_rar_res = inspect_archive(rar_vols[1])
    gui_rar_items, gui_rar_vols = _inspect_archive_entries(str(rar_vols[1]))
    assert insp_rar_res.kind == "rar4_store_resume"
    assert insp_rar_res.is_resume is True
    assert [e.name for e in gui_rar_items] == ["data.bin"]
    assert len(gui_rar_vols) == 2


def test_headless_imports_do_not_load_gui_or_unrelated_formats() -> None:
    """Headless CLI and lazy package imports avoid loading PySide6, GUI, or unused formats (A3)."""
    code = (
        "import sys\n"
        "import zeroextract.cli.main\n"
        "assert 'zeroextract.cli.gui' not in sys.modules, 'gui loaded eagerly'\n"
        "assert 'PySide6' not in sys.modules, 'PySide6 loaded eagerly'\n"
        "assert 'zeroextract.formats.zip_reverse' not in sys.modules, 'zip_reverse loaded eagerly'\n"
        "assert 'zeroextract.formats.rar_sparse' not in sys.modules, 'rar_sparse loaded eagerly'\n"
        "assert 'zeroextract.formats.sevenz_sparse' not in sys.modules, 'sevenz_sparse loaded eagerly'\n"
        "from zeroextract.cli import create_parser, TerminalUI, normalize_windows_path\n"
        "assert 'zeroextract.cli.gui' not in sys.modules, 'gui loaded by lazy cli __init__'\n"
        "from zeroextract.formats import ZipReverseExtractor\n"
        "assert 'zeroextract.formats.rar_sparse' not in sys.modules, 'rar_sparse loaded on zip import'\n"
        "assert 'zeroextract.formats.sevenz_sparse' not in sys.modules, 'sevenz_sparse loaded on zip import'\n"
        "print('HEADLESS_OK')\n"
    )
    res = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True)
    assert res.returncode == 0, f"stdout={res.stdout!r}, stderr={res.stderr!r}"
    assert "HEADLESS_OK" in res.stdout


def test_local_media_excluded_from_git_and_manifest() -> None:
    """Local film/demo media and internal docs are excluded from git and source manifests (A4)."""
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    manifest = (REPO_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    for pattern in ("/Promo Raw/", "/film/", "/launch-film/", "/demo/", "/ship_eating_apple.jpg", "/ZeroExtract_Software_Engineering_Review.md"):
        assert pattern in gitignore
    for prune_rule in ("prune Promo Raw", "prune demo", "prune film", "prune launch-film", "prune .agents"):
        assert prune_rule in manifest

    if (REPO_ROOT / ".git").exists():
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for forbidden in ("Promo Raw", "film/", "launch-film/", "demo/", "ship_eating_apple.jpg", "ZeroExtract_Software_Engineering_Review.md"):
            assert forbidden not in status
