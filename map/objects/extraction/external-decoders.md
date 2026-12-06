---
type: object
cluster: extraction
universe: live
status: verified
entity: zeroextract/formats/external.py
verified_at: 2026-12-05 (3c99b12)
---

# External Decoders (`rar_sparse`, `sevenz_sparse`, `external`)

Full-source-retention extractors for compressed RAR4/RAR5 (`UnRAR`) and 7z (`7z`/`7zz`/`7za`) archives using atomic `.unpack_part` staging and upfront disk-budget validation.

## Why this shape

Compressed RAR5 and solid 7z archives cannot safely drop consumed prefix bytes mid-stream; retaining the source archive while enforcing upfront preflight space budgets and CRC32-verified staging protects user data.

## Shape

- `validate_external_targets()` (`zeroextract/formats/external.py:31`) rejects output and `.unpack_part` path collisions before decoding.
- `RarSparseExtractor` (`zeroextract/formats/rar_sparse.py`) and `SevenZSparseExtractor` (`zeroextract/formats/sevenz_sparse.py`) share `external.py` staging and `.<archive>.zeroextract-journal.json` resume checks.
- Fresh solid archives with member checksums can use one decoder process. Each member is staged and checked against its archive checksum. The last member also waits for the decoder to finish successfully. Resumed jobs use individual member extraction.

Citations: `zeroextract/formats/external.py:1-60`, `zeroextract/formats/rar_sparse.py:1-48`, `zeroextract/formats/sevenz_sparse.py:1-58`

## Connected to

- **owns:** `validate_external_targets`, `compute_file_crc32`, `check_verified_completed`
- **owned-by:** `zeroextract.formats`
- **joins:** [preflight-report.md](preflight-report.md), [transaction-journal.md](../filesystem-safety/transaction-journal.md)
- **looks-like-but-is-not:** [rar-store.md](rar-store.md) (pure-Python RAR4 Store `-m0` sparse/unlink engine)

## If you change this

- **Hits:** `tests/unit/test_formats.py`, `tests/e2e/test_tier1_features.py`, `zeroextract/app/preflight.py`
- **Does not hit:** `zeroextract/fs/truncator.py`

## Surfaces

| Surface | Role |
|---|---|
| Compressed `.rar` / `.7z` extraction | Invokes `UnRAR` or `7z` with source retention |

## See

- Source: `zeroextract/formats/external.py`
- Source: `zeroextract/formats/rar_sparse.py`
- Source: `zeroextract/formats/sevenz_sparse.py`
