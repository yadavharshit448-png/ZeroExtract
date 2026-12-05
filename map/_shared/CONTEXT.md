# Shared Project Rules (Factory)

Stable invariants across all tasks in ZeroExtract. Load only the rule file needed for your task:

| Rule File | Load When |
|---|---|
| [commands.md](commands.md) | Installing, testing, or building Windows binaries |
| [cross-platform.md](cross-platform.md) | Touching `fs/`, `cli/`, `ctypes`, paths, or tests |
| [release-rules.md](release-rules.md) | Bumping versions, touching `docs/`, `MANIFEST.in`, or `scripts/release.py` |
| [gui-ux-rules.md](gui-ux-rules.md) | Editing `zeroextract/cli/gui.py` or user-facing labels |
