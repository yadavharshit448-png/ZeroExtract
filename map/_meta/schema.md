# System Map Schema

Closed set of node types inside `map/`:

## Node Types

| `type` | Lives in | Purpose | Template |
|---|---|---|---|
| `object` | `objects/<cluster>/<slug>.md` | Durable module, data structure, or subsystem boundary | [`_templates/object.md`](../_templates/object.md) |
| `process` | `processes/<slug>.md` | Repeatable movement across objects (Input → Movement → Output) | [`_templates/process.md`](../_templates/process.md) |

## Required Frontmatter

- **`object`**: `type: object`, `cluster`, `universe` (`live` | `leftover` | `ghost`), `status` (`stub` | `verified` | `stale`), `entity` (repo-relative path), `verified_at` (date/commit when `status: verified`).
- **`process`**: `type: process`, `status` (`stub` | `verified` | `stale`), `consumes` (list of relative object card paths), `produces` (list of outputs or object paths), `verified_at`.
