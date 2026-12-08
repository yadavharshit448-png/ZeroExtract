# Security Policy

ZeroExtract extracts untrusted archives in-place on user drives, so data safety, path sanitization, and local IPC boundaries are treated as critical security invariants.

## Supported Versions

| Version | Supported |
|---|---|
| `0.4.x` (latest release on `main`) | Yes |
| `< 0.4.0` | No — please upgrade to the latest release |

## Reporting a Vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Instead, please report suspected vulnerabilities privately using **GitHub Security Advisories**:
1. Go to the repository's **Security** tab → **Advisories** → **Report a vulnerability** (`https://github.com/yadavharshit448-png/ZeroExtract/security/advisories/new`).
2. Include:
   - ZeroExtract version (`zeroextract --version`) and OS/filesystem (e.g., Windows 11 NTFS, Ubuntu 24.04 ext4)
   - A minimal proof-of-concept archive or reproduction steps (without destructive payloads if possible)
   - Expected vs. actual behavior

You can expect an acknowledgment within **72 hours** and status updates as a fix is verified and released.

## Security Guarantees & Design Boundaries

- **Path Traversal & Link Safety**: Archive member paths escaping the target destination directory (`PathTraversalError`), unsafe symlinks/hardlinks, and macOS case/Unicode collisions are rejected before writing or mutating files.
- **Authenticated Crash-Recovery Journals**: Sidecar resume journals and restore state use HMAC-SHA256 integrity checks and durable atomic replacement (`os.fsync` / `MoveFileExW`) so interrupted extractions cannot resume from tampered or truncated state.
- **No Remote Execution / Zero Telemetry**: ZeroExtract runs 100% offline with no network telemetry, update beacons, or embedded web runtimes.
- **Windows Explorer IPC Isolation**: `zeroextract-explorer.exe` uses a current-user SID-restricted Windows named pipe (`FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`), peer PID/session/SID validation, and mutual HMAC challenge-response authentication.
- **Verify Official Downloads**: Always verify the SHA-256 checksum published on the [official download page](https://zeroextract.vercel.app/#download) or GitHub Releases (`SHA256SUMS.txt`) before running `zeroextract.exe`, `zeroextract-cli.exe`, `zeroextract-explorer.exe`, or macOS `.dmg` builds.
