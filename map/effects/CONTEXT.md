# Change-Impact Index

Open only the cards listed for the area you are modifying, plus check external consumers below.

| If you are changing... | Open these cards first | Watch out for (Does not hit) |
|---|---|---|
| CLI flags, exit codes, or `--gui` launch | [cli-main.md](../objects/cli-gui/cli-main.md), [preflight-and-extract.md](../processes/preflight-and-extract.md) | Must NOT eagerly import `gui.py` or `PySide6` |
| Desktop GUI widgets, copy, or dialogs | [desktop-gui.md](../objects/cli-gui/desktop-gui.md), [gui-ux-rules.md](../_shared/gui-ux-rules.md) | Keep plain-language copy; test offscreen Qt |
| Windows right-click menu or single-instance IPC | [explorer-ipc.md](../objects/cli-gui/explorer-ipc.md), [desktop-gui.md](../objects/cli-gui/desktop-gui.md) | Must match `install_context_menu.bat` & `run_zeroextract.py` |
| Archive inspection, `--dry-run`, or budget simulation | [preflight-report.md](../objects/extraction/preflight-report.md), [headroom-monitor.md](../objects/filesystem-safety/headroom-monitor.md) | Do not duplicate format detection inside `gui.py` |
| Single ZIP extraction or `--recover` | [zip-reverse.md](../objects/extraction/zip-reverse.md), [reverse-truncator.md](../objects/filesystem-safety/reverse-truncator.md) | Does not affect `rar_store.py` |
| Compressed RAR4/RAR5 or 7z external decoding | [external-decoders.md](../objects/extraction/external-decoders.md), [preflight-report.md](../objects/extraction/preflight-report.md) | Retains source archive; requires `UnRAR` / `7z` |
| Multipart RAR4 Store or Split ZIP cleanup | [rar-store.md](../objects/extraction/rar-store.md), [multi-volume.md](../objects/extraction/multi-volume.md), [sparse-puncher.md](../objects/filesystem-safety/sparse-puncher.md) | Requires `os.fsync` + `unlink_intent` before deletion |
| macOS filesystem support or CI | [cross-platform.md](../_shared/cross-platform.md), [sparse-puncher.md](../objects/filesystem-safety/sparse-puncher.md), [transaction-journal.md](../objects/filesystem-safety/transaction-journal.md) | Keep capability checks on disposable files |
| Release version, `README.md` tag snippet, or `docs/` | [release-bump-and-verify.md](../processes/release-bump-and-verify.md), [release-rules.md](../_shared/release-rules.md) | `scripts/release.py` checks exact strings in `README.md` & `docs/index.html` |

## External Consumers (Pointing Into the Tree)

- **PyInstaller spec (`zeroextract.spec`)**: Bundles `run_zeroextract.py` into `dist/zeroextract.exe` and `dist/zeroextract-explorer.exe`.
- **Windows Registry (`install_context_menu.bat`)**: Registers `%LOCALAPPDATA%\Programs\ZeroExtract\zeroextract-explorer.exe --explorer <action> "%1"`.
- **GitHub Pages (`docs/index.html`, `docs/app.js`)**: Deep-links to `README.md#corruption--crash-safeguards` and `README.md#option-2-install-from-source-python-39` and reads GitHub Releases API for `zeroextract.exe` + SHA-256.
- **GitHub Actions (`.github/workflows/release.yml`)**: Calls `scripts/release.py` and runs the [cross-platform CI matrix](../_shared/cross-platform.md).
