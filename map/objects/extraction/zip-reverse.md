---
type: object
cluster: extraction
universe: live
status: verified
entity: zeroextract/formats/zip_reverse.py
verified_at: 2026-12-05 (3c99b12)
---

# Reverse ZIP / ZIP64 Extractor (`ZipReverseExtractor`)

Extracts single-volume ZIP and ZIP64 archives strictly tail-to-head by physical header offset and truncates the archive tail after each durably committed entry.

## Why this shape

Reversing physical entry order frees trailing bytes immediately via `ReverseTruncator` without shifting earlier entries, keeping peak extra disk overhead bounded to the largest single member plus headroom.

## Shape

- Supports STORE (`0`) and DEFLATE (`8`), ZipCrypto (`_ZipCryptoDecrypter`), and ZIP64 locators.
- Rejects Zip Slip traversal (`PathTraversalError`), bad signatures (`BadZipSignatureError`), CRC mismatches (`ChecksumError`), and unsupported compression (`UnsupportedCompressionError`).
- `--recover` validates unambiguous Local File Headers on EOCD-less ZIPs before resuming.

Citations: `zeroextract/formats/zip_reverse.py:28-67`, `zeroextract/formats/zip_reverse.py:226`, `zeroextract/formats/zip_reverse.py:251`

## Connected to

- **owns:** `ZipReverseExtractor`, `ZipEntry`, `ZipFormatError` hierarchy
- **owned-by:** `zeroextract.formats`
- **joins:** [reverse-truncator.md](../filesystem-safety/reverse-truncator.md), [transaction-journal.md](../filesystem-safety/transaction-journal.md)
- **looks-like-but-is-not:** [multi-volume.md](multi-volume.md) (which handles `.z01`/`.zip.001` split sets)

## If you change this

- **Hits:** `tests/unit/test_formats.py`, `tests/e2e/test_tier1_features.py`, `zeroextract/app/preflight.py`
- **Does not hit:** `zeroextract/formats/rar_store.py`

## Surfaces

| Surface | Role |
|---|---|
| Single `.zip` / `.zip64` extraction | Primary space-reclaiming format engine |

## See

- Source: `zeroextract/formats/zip_reverse.py`
