# Security Policy

## Supported Versions

`v0.1.2` and later on `main`.

## Reporting a Vulnerability

Use GitHub **Report a vulnerability** (Private Vulnerability Reporting) on this repository. Do not open a public issue for exploitable findings. Include reproduction steps, affected file/line, and impact. Expect an initial response within 7 days.

## Scope & Hard Boundaries

- `gates/**` and `skills/**` are MIT, zero-`bpy` and must never execute downloaded third-party binaries or vendored upstream code.
- `foundry/**` are GPL-3.0-only Blender headless scripts. They must write outputs only under the caller-supplied `--out-dir` (per-script subdirs under `./out` by default) and never to host application directories or other protected paths.
- Generated assets (`.blend`, `.glb`, textures) are `CC0-1.0`; verify Track-1 bundles with `gates/cc0_license_gate.py check-manifest --require-pass`.
- Never commit tokens, private keys, personal emails, local machine paths, `.env*`, or AI-client private state (`.workbuddy/`, `.workbuddy-ai/`). `npm run hygiene` enforces these rules.

## License Contamination Reports

Report any `NOASSERTION`, non-commercial, or GPL-3.0-only source found in `gates/**`, `skills/**`, `recipes/**`, or `tests/**` under the same private reporting channel. See `LICENSING.md` for the three-track isolation table.
