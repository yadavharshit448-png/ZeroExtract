# Walking the ZeroExtract System Map

## Universes

| Universe | Meaning |
|---|---|
| `live` | Active production code path. Cite and implement against these. |
| `leftover` | Retained for backwards compatibility (e.g., legacy `.unpack_journal.json` in output dir). |
| `ghost` | Planned or referenced in old docs, not wired. Do not implement against these. |

## Reading Protocol (Under 8,000 Tokens per Slice)

1. Start at root [AGENTS.md](../AGENTS.md) → [map/AGENTS.md](AGENTS.md).
2. Before modifying any file, open [effects/CONTEXT.md](effects/CONTEXT.md) and read only the object/process cards listed for your change.
3. Never hand-edit any `_index.md`; regenerate with `python -I map/_tools/index.py <folder>`.
4. After changing cards or links, run `python -I map/_tools/links.py map`.

## Check

`python -I map/_tools/links.py map` exits `0` with `0 broken`.
