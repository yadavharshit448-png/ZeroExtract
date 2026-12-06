"""Unit and smoke tests for the ZeroExtract PySide6 desktop GUI."""

from __future__ import annotations

import os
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
    assert "progress file" in _friendly_error_message("Resume journal malformed JSON").lower()


def test_gui_finder_file_open_queues_until_window_is_ready(tmp_path, monkeypatch) -> None:
    from zeroextract.cli import gui

    if not gui.HAS_PYSIDE6:
        pytest.skip("PySide6 not installed")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = gui.QApplication.instance() or gui.QApplication([])
    handler = gui._FinderFileOpenHandler(app)
    archives = [tmp_path / "startup file.zip", tmp_path / "next archive.zip"]
    for archive in archives:
        with zipfile.ZipFile(archive, "w"):
            pass
    try:
        app.sendEvent(app, gui.QtGui.QFileOpenEvent(gui.QtCore.QUrl.fromLocalFile(str(archives[0]))))
        handler._open_pending()
        assert list(map(Path, handler.paths)) == [archives[0]]

        settings = gui.QtCore.QSettings(str(tmp_path / "settings.ini"), gui.QtCore.QSettings.IniFormat)
        monkeypatch.setattr(gui.QtCore, "QSettings", lambda *_: settings)
        monkeypatch.setattr(gui.ZeroExtractWindow, "_inspect_in_background", lambda *_: None)
        window = handler.window = gui.ZeroExtractWindow()
        window.is_extracting = True
        app.sendEvent(app, gui.QtGui.QFileOpenEvent(str(archives[1])))
        handler._open_pending()
        assert window.archive_queue == []

        window.is_extracting = False
        handler._open_pending()
        assert list(map(Path, window.archive_queue)) == [archive.resolve() for archive in archives]
        assert window.stack.currentIndex() == 1
    finally:
        handler.timer.stop()
        app.removeEventFilter(handler)
        if handler.window is not None:
            handler.window.is_extracting = False
            handler.window.close()
        handler.deleteLater()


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
        if os.environ.get("ZEROEXTRACT_REQUIRE_GUI_TESTS") == "1":
            pytest.fail("PySide6 must be installed when ZEROEXTRACT_REQUIRE_GUI_TESTS=1")
        pytest.skip("PySide6 not installed in this environment")

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    zp = tmp_path / "game_pack.zip"
    out_dir = tmp_path / "extracted"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("bin/readme.txt", b"Hello ZeroExtract GUI!" * 100)
        zf.writestr("bin/assets.dat", bytes(3 * 1024**2), compress_type=zipfile.ZIP_STORED)
    read_usage = gui_mod._archive_disk_usage_reader(str(zp))
    initial_usage = read_usage()

    app = gui_mod.QApplication.instance() or gui_mod.QApplication([])
    settings = gui_mod.QtCore.QSettings(str(tmp_path / "settings.ini"), gui_mod.QtCore.QSettings.IniFormat)
    monkeypatch.setattr(gui_mod.QtCore, "QSettings", lambda *_: settings)
    win = gui_mod.ZeroExtractWindow()
    try:
        # 1. Hero Drop Zone on launch
        assert win.stack.currentIndex() == 0
        assert win.theme_preference == "system"
        assert win.log_drawer.isVisible() is False
        mark = win.findChild(gui_mod.QLabel, "AppMark")
        assert mark is not None and not mark.pixmap().isNull()

        # 2. Drop a temporary ZIP into the window without requesting a file move.
        mime = gui_mod.QtCore.QMimeData()
        mime.setUrls([gui_mod.QtCore.QUrl.fromLocalFile(str(zp))])
        qt = gui_mod.Qt
        actions = qt.DropAction.CopyAction | qt.DropAction.MoveAction
        move = gui_mod.QDropEvent(gui_mod.QtCore.QPointF(), qt.DropAction.MoveAction,
                                 mime, qt.MouseButton.LeftButton, qt.KeyboardModifier.ShiftModifier)
        win.dropEvent(move)
        assert not move.isAccepted()
        assert win.stack.currentIndex() == 0
        for event_class in (gui_mod.QDragEnterEvent, gui_mod.QDragMoveEvent):
            event = event_class(gui_mod.QtCore.QPoint(), actions,
                                mime, qt.MouseButton.LeftButton, qt.KeyboardModifier.ShiftModifier)
            app.sendEvent(win, event)
            assert event.isAccepted()
            assert event.dropAction() == qt.DropAction.CopyAction
        drop = gui_mod.QDropEvent(gui_mod.QtCore.QPointF(), actions,
                                 mime, qt.MouseButton.LeftButton, qt.KeyboardModifier.ShiftModifier)
        app.sendEvent(win, drop)
        assert drop.isAccepted()
        assert drop.dropAction() == qt.DropAction.CopyAction
        assert win.archive_queue == [str(zp)]
        assert win.stack.currentIndex() == 1
        assert win.adv_drawer.isVisible() is False
        assert "Verify files before extracting" in win.chk_verify.text()
        assert "Test without changing files" in win.chk_dry.text()
        assert "Fix damaged ZIP" in win.chk_recover.text()

        # 3. Light/Dark toggle
        win._set_theme("light")
        assert win.dark_mode is False
        win._set_theme("dark")
        assert win.dark_mode is True
        assert settings.value("appearance") == "dark"

        measurements = []
        win.signals.space_saved.connect(measurements.append)

        # Cancel the first review, then accept it and run the real extraction.
        original_exec = gui_mod.QMessageBox.exec

        def cancel_review(dialog):
            gui_mod.QTimer.singleShot(0, dialog.defaultButton().click)
            return original_exec(dialog)

        monkeypatch.setattr(gui_mod.QMessageBox, "exec", cancel_review)
        win.start_extraction(dest_override=str(out_dir))
        assert win.stack.currentIndex() == 1
        assert zp.exists() and not out_dir.exists()
        assert not settings.value("confirmed_in_place", False, type=bool)

        def confirm_review(dialog):
            gui_mod.QTimer.singleShot(0, next(
                button.click for button in dialog.buttons()
                if dialog.buttonRole(button) == gui_mod.QMessageBox.AcceptRole
            ))
            return original_exec(dialog)

        monkeypatch.setattr(gui_mod.QMessageBox, "exec", confirm_review)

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

        opened_folders: list[str] = []
        monkeypatch.setattr(gui_mod, "_open_folder", opened_folders.append)
        win.open_folder_btn.click()
        app.processEvents()
        assert opened_folders == [str(out_dir)]

        remaining_usage = read_usage()
        if initial_usage is not None and remaining_usage is not None:
            assert measurements[-1] == initial_usage - remaining_usage
        assert settings.value("confirmed_in_place", False, type=bool)

        # Later runs skip review for a new folder but still ask for an existing one.
        monkeypatch.setattr(gui_mod.QMessageBox, "exec", cancel_review)
        assert win._confirm_extraction([str(zp)], str(tmp_path / "new"), False)
        assert not win._confirm_extraction([str(zp)], str(out_dir), False)
        assert not win._confirm_extraction([str(zp)], str(tmp_path), True)

        # Report reclaimed space past Qt's signed 32-bit integer boundary.
        win.signals.space_saved.emit(5 * 1024**3)
        assert win.m_saved[1].text() == "5.00 GB"
    finally:
        win.close()
        app.processEvents()


def test_locate_split_part_moves_and_checks_archive(tmp_path, monkeypatch) -> None:
    from zeroextract.cli import gui
    from tests.fixtures.archive_builder import create_multi_part_zip

    if not gui.HAS_PYSIDE6:
        if os.environ.get("ZEROEXTRACT_REQUIRE_GUI_TESTS") == "1":
            pytest.fail("PySide6 must be installed when ZEROEXTRACT_REQUIRE_GUI_TESTS=1")
        pytest.skip("PySide6 not installed in this environment")

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    parts = create_multi_part_zip(
        tmp_path / "split.zip",
        {"game.bin": bytes(range(256)) * 64},
        max_volume_size=2048,
        split_format="pkware",
        compression=zipfile.ZIP_STORED,
    )
    missing = parts[1]
    other_folder = tmp_path / "other"
    other_folder.mkdir()
    selected = missing.rename(other_folder / missing.name)
    payload = selected.read_bytes()
    app = gui.QApplication.instance() or gui.QApplication([])
    win = gui.ZeroExtractWindow()
    reports = []
    win.signals.test_done.connect(lambda *args: reports.append(args))
    monkeypatch.setattr(gui.QFileDialog, "getOpenFileNames", lambda *_: ([str(selected)], ""))
    exec_dialog = gui.QMessageBox.exec

    def review(dialog, approve):
        button = dialog.defaultButton()
        if approve:
            button = next(btn for btn in dialog.buttons() if dialog.buttonRole(btn) == gui.QMessageBox.AcceptRole)
        gui.QTimer.singleShot(0, button.click)
        return exec_dialog(dialog)

    try:
        win.load_archives([str(parts[-1])])
        assert not win.locate_parts_btn.isHidden()
        monkeypatch.setattr(gui.QMessageBox, "exec", lambda dialog: review(dialog, False))
        win.locate_parts_btn.click()
        assert selected.is_file()
        assert not missing.exists()

        monkeypatch.setattr(gui.QMessageBox, "exec", lambda dialog: review(dialog, True))
        monkeypatch.setattr(gui.QMessageBox, "information", lambda *_: None)
        monkeypatch.setattr(gui.QMessageBox, "warning", lambda *_: None)
        win.locate_parts_btn.click()
        deadline = time.monotonic() + 10
        while not reports and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)

        assert len(reports) == 1 and reports[0][0], reports
        assert not selected.exists()
        assert missing.read_bytes() == payload
        assert not (tmp_path / "split").exists()

        other = other_folder / missing.name
        other.write_bytes(payload)
        with pytest.raises(ValueError, match="already exists"):
            gui._plan_part_moves(parts[-1], [str(other)])
        assert other.read_bytes() == payload
    finally:
        win.close()
        app.processEvents()

def test_progress_metrics_estimates_rate_when_extractor_only_reports_bytes(monkeypatch) -> None:
    from zeroextract.cli import ui as ui_module

    samples = iter([10.0, 11.0, 12.0, 13.0])
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: next(samples))
    ui = ui_module.TerminalUI()
    assert ui.progress_metrics(100, 1000) == ("—", "--:--")
    assert ui.progress_metrics(300, 1000) == ("200.00 B/s", "00:04")
    assert ui.progress_metrics(1, 100) == ("—", "--:--")
    assert ui.progress_metrics(100, 100) == ("99.00 B/s", "00:00")


@pytest.mark.parametrize("shared_folder", [False, True])
def test_queued_archives_with_the_same_filename(tmp_path, monkeypatch, shared_folder) -> None:
    from zeroextract.cli import gui

    if not gui.HAS_PYSIDE6:
        pytest.skip("PySide6 not installed in this environment")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    archives = [tmp_path / "first.zip", tmp_path / "second.zip"]
    for archive in archives:
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("MD5/checksums.md5", archive.stem)

    app = gui.QApplication.instance() or gui.QApplication([])
    win = gui.ZeroExtractWindow()
    monkeypatch.setattr(win, "_confirm_extraction", lambda *_: True)
    first_dir = tmp_path / "first"
    try:
        win.load_archives([str(path) for path in archives], preview=False)
        win.start_extraction(dest_override=str(first_dir) if shared_folder else None)
        deadline = time.monotonic() + 10
        while win.is_extracting and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)
        assert not win.is_extracting
        assert (first_dir / "MD5/checksums.md5").read_text() == "first"
        if shared_folder:
            assert "destination file already exists" in win.outcome_body.text()
            assert archives[1].exists()
            win.back_btn.click()
            assert win.current_archive == str(archives[1])
        else:
            assert (tmp_path / "second/MD5/checksums.md5").read_text() == "second"
            assert win.outcome_title.text() == "Your files are ready"
    finally:
        win.close()
        app.processEvents()
