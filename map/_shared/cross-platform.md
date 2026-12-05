# Cross-Platform CI Rules

CI runs every push and PR across `windows-latest` and `ubuntu-latest` on Python `3.9`, `3.12`, and `3.13` (plus offscreen PySide6 GUI tests on `3.12`).

1. **Guard Windows-only APIs with `sys.platform == "win32"`**:
   - `ctypes.WinDLL("kernel32", ...)` and `ctypes.get_last_error()` do not exist on Linux; use `getattr(ctypes, "get_last_error", None)` or platform guards.
   - `normalize_windows_path()` converts `/` to `\`; never run it on POSIX paths.
2. **Headroom Checks on Non-Existent Paths**:
   - When checking disk headroom for an `--output-dir` that does not exist yet, walk up to the nearest existing ancestor directory before calling disk space APIs.
3. **Portable Tests**:
   - Do not hardcode Windows drive letters (e.g., `Z:\...`) in tests that run on Linux — branch on `sys.platform == "win32"`.
   - Always copy archive fixtures to a temporary directory before running ZeroExtract, since in-place extraction mutates/truncates/punches holes in source archives.
4. **Headless CLI Isolation**:
   - Keep `dependencies = []` in `pyproject.toml`. Never import `zeroextract.cli.gui` or `PySide6` on `import zeroextract.cli.main`.
