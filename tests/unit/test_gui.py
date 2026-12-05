"""Unit and smoke tests for the ZeroExtract PySide6 desktop GUI."""

from __future__ import annotations

import time
import zipfile
from pathlib import Path

import pytest


def test_launch_gui_missing_pyside6_returns_1(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import zeroextract.cli.gui as gui_mod

    monkeypatch.setattr(gui_mod, "HAS_PYSIDE6", False)
    rc = gui_mod.launch_gui()
    captured = capsys.readouterr()
    assert rc == 1
    assert "PySide6" in captured.err
    assert "zeroextract[gui]" in captured.err


def test_friendly_error_message_translations() -> None:
    from zeroextract.cli.gui import _friendly_error_message

    assert "password" in _friendly_error_message("Archive is encrypted, password required").lower()
    assert "damaged" in _friendly_error_message("Bad CRC-32 for file data.bin").lower()
    assert "free disk space" in _friendly_error_message("Insufficient headroom budget").lower()
    assert "fix damaged zip" in _friendly_error_message("End of central directory not found").lower()
    assert "could not be found" in _friendly_error_message("No such file or directory").lower()


def test_build_stylesheet_dark_and_light() -> None:
    from zeroextract.cli.gui import _build_stylesheet

    dark_qss = _build_stylesheet(True)
    light_qss = _build_stylesheet(False)
    assert "#0b1120" in dark_qss
    assert "#f1f5f9" in light_qss
    assert dark_qss != light_qss


def test_pyside6_window_hero_workspace_theme_and_extraction_smoke(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import zeroextract.cli.gui as gui_mod

    if not gui_mod.HAS_PYSIDE6:
        pytest.skip("PySide6 not installed in this environment")

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    zp = tmp_path / "game_pack.zip"
    out_dir = tmp_path / "extracted"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("bin/readme.txt", b"Hello ZeroExtract GUI!" * 100)

    app = gui_mod.QApplication.instance() or gui_mod.QApplication([])
    win = gui_mod.ZeroExtractWindow()
    try:
        # 1. Hero Drop Zone on launch
        assert win.stack.currentIndex() == 0
        assert win.dark_mode is True
        assert win.log_drawer.isVisible() is False

        # 2. Load archive -> Workspace page
        win.load_archives([str(zp)], append=False, preview=True)
        assert win.stack.currentIndex() == 1
        assert win.adv_drawer.isVisible() is False
        assert "Verify files before extracting" in win.chk_verify.text()
        assert "Test without changing files" in win.chk_dry.text()
        assert "Fix damaged ZIP" in win.chk_recover.text()

        # 3. Light/Dark toggle
        win._toggle_theme()
        assert win.dark_mode is False
        win._toggle_theme()
        assert win.dark_mode is True

        # 4. Run real extraction via GUI -> Completion state
        win.start_extraction(dest_override=str(out_dir))
        assert win.stack.currentIndex() == 2

        deadline = time.monotonic() + 10.0
        while win.is_extracting and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)
        app.processEvents()

        assert not win.is_extracting
        assert not win.outcome_card.isHidden()
        assert not win.open_folder_btn.isHidden()
        assert (out_dir / "bin" / "readme.txt").exists()
        assert win.progress_bar.value() == 100
    finally:
        win.close()
        app.processEvents()
