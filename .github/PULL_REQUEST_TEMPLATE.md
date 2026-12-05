## Summary

Describe what changed and why.

## Type of Change

- [ ] Bug fix
- [ ] New feature / format improvement
- [ ] Desktop GUI / plain-language UX update
- [ ] Documentation / ICM map update
- [ ] Build / CI / release change

## Verification

- [ ] `python -m pytest tests/unit` passes
- [ ] `python tests/run_e2e_tests.py --tier all` passes
- [ ] Headless CLI import check passes (`zeroextract.cli.gui` and `PySide6` not loaded on `import zeroextract.cli.main`)
- [ ] Offscreen GUI tests pass (if GUI files were modified)

## Checklist

- [ ] No new third-party runtime dependencies added to core `dependencies` in `pyproject.toml`
- [ ] Windows-only Win32 calls are guarded behind `sys.platform == "win32"`
- [ ] User-facing GUI/README copy avoids unexplained technical jargon
