# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :---: |
| `0.1.x` | Yes |

## Offline & Zero-Telemetry Design

`h5-ship-preflight` runs 100% offline on local directories, `.zip` archives, and video files:
- **Zero outbound network requests**: The tool never uploads builds, filenames, media, or telemetry.
- **Archive safety guards**: `.zip` inspection validates entry paths against directory traversal (`../` Zip-Slip) without extracting files to disk, caps total uncompressed stream inspection at `1 GiB`, and bounds per-file memory reads.

## Reporting a Vulnerability

If you discover a security issue (for example, an archive parsing bypass, command-argument injection when invoking `ffprobe`/`ffmpeg`, or a ReDoS regular expression in secret scanning), please report it privately via **GitHub Private Vulnerability Reporting**:

- <https://github.com/yinxingchen/h5-ship-preflight/security/advisories/new>

Please do not open a public issue for undisclosed security vulnerabilities. We aim to acknowledge reports within 72 hours and ship a patched release promptly.
