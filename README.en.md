# blender-cc0-foundry

[English](README.en.md) · [简体中文](README.md)

[![CI](https://github.com/ZenHG/blender-cc0-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/ZenHG/blender-cc0-foundry/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/ZenHG/blender-cc0-foundry)](https://github.com/ZenHG/blender-cc0-foundry/releases)

Engine-agnostic **Blender 5.3+ upstream modeling compilers**, **zero-`bpy` glTF 2.0 / MikkTSpace / CC0 license gates**, and a reusable **Agent Skill** (`skills/blender-upstream-foundry`) designed for cross-project reuse (Three.js, Godot, Unity, Unreal) and pure-`CC0-1.0` base-mesh libraries.

> **Status**: `v0.1.2` released; Blender 5.3.1 headless end-to-end checks and GitHub Actions CI are green.

## Why This Exists

Most public Blender AI/skill packs fall into one of two failure modes:

- Prompt-only skill collections with no executable geometry, deformation, or binary glTF gates.
- Mixed-license repositories blending `GPL-3.0` addons, `NOASSERTION` scripts, or non-commercial model outputs into asset bundles.

`blender-cc0-foundry` enforces strict **three-track isolation**:

| Directory | License | Runtime | Role |
| :--- | :--- | :--- | :--- |
| `foundry/` | **GPL-3.0-only** (`import bpy`; verbatim text in `foundry/LICENSE-GPL-3.0`) | Blender 5.3 headless | OpenVDB SDF blockouts, Mid-Poly + `WeightedNormal` + 1K 4-band Trim Sheet, native 2D Pattern Cloth Sewing, Shape-Key Joint Regressor, and rigged/node-only GLB deformation auditor |
| `gates/` | **MIT** (zero `bpy`) | Python (`numpy`/`scipy`) / Node 22+ | Binary glTF watertight & MikkTSpace `TANGENT.w = -1` probe, 12 fps `STEP` animation post-processor, Track-1 `CC0-1.0` SHA-256 manifest gate, skill/API and open-source hygiene checkers |
| `skills/` & `recipes/` | **MIT** (Markdown only) | Coding agents | Reusable `blender-upstream-foundry` Agent Skill (`SKILL.md <= 120L` + 4 deep references) and decoupled bridge recipes for upstream prebuilt tools (`linger-skydive`, `DeskDive`, `matforge-mcp`) |

Generated outputs (`.blend`, `.glb`, textures) produced by `foundry/` are **not** GPL-infected; per Blender's official FAQ, files created with Blender are not derivative works of Blender. Track-1 authored outputs carry `CC0-1.0` manifests verified by `gates/cc0_license_gate.py`.

## Layout

```text
blender-cc0-foundry/
├── foundry/                         # [GPL-3.0-only] Blender 5.3 headless bpy scripts
│   ├── _bpyx.py                     # Minimal context guards & atomic JSON writer
│   ├── openvdb_sdf_blockout.py      # Native OpenVDB Volume Grid SDF watertight blockouts
│   ├── midpoly_trimsheet_prop.py    # Mid-Poly + WeightedNormal + 1K 4-band Trim Sheet
│   ├── cloth_sewing_garment.py      # Native 2D Pattern Cloth Sewing (zero leg-bone weights)
│   ├── joint_regressor.py           # Shape-Key V(beta) -> EditBone pivot J(beta) regressor
│   ├── audit_gltf_rig.py            # Strict 1.65x stretch, cloth-leg-zero & node-only auditor
│   └── LICENSE-GPL-3.0              # Verbatim GNU GPL-3.0-only text for foundry/
├── gates/                           # [MIT] Zero-bpy CLI gates & validators
│   ├── glb_probe.py                 # Binary watertight, MikkTSpace w=-1, ORM & optional rig check
│   ├── enforce_stepped_gltf.mjs     # 12 fps STEP animation resampler (@gltf-transform)
│   ├── cc0_license_gate.py          # Track-1 pure-CC0 SHA-256 anti-pollution gate
│   ├── skill_guard.mjs              # SKILL.md budget, link & Blender 5.3 API hygiene guard
│   └── hygiene.mjs                  # Open-source hygiene gate (single license, leaks, SPDX, bilingual README)
├── skills/
│   └── blender-upstream-foundry/    # Installable Agent Skill (SKILL.md + 4 references)
├── recipes/                         # External integration guides (zero vendored upstream code)
│   ├── ds41-skydive-delegation.md   # DeepSeek-V4.1-Flash API + prebuilt Skydive runner routing
│   └── matforge-trimsheet-bridge.md # Material Maker headless Trim Sheet export bridge
├── tests/                           # Pure-Python unit tests & fixtures
├── .github/workflows/ci.yml         # GitHub Actions CI (gates, hygiene & unit tests)
├── .githooks/pre-commit             # Local pre-commit gate (enable with npm run hooks)
├── .gitattributes                   # Enforce LF for verbatim license text
├── .gitignore                       # Ignore local private state & build outputs
├── LICENSE                          # Root MIT text (GitHub-recognized)
├── LICENSING.md                     # Three-track isolation & redistribution boundaries
├── SECURITY.md                      # Security policy & vulnerability reporting
├── README.md                        # 简体中文
├── README.en.md                     # English
├── package.json
└── package-lock.json
```

## Quickstart (Local Prerequisites: Node >= 22, Python 3.10+ with `numpy`/`scipy`, Blender 5.3+)

```bash
# 1. Install zero-bpy JS dependencies
npm install

# 2. Zero-Blender checks: hygiene, Skill/API guard & unit tests (optional local pre-commit)
npm run hooks
npm run hygiene
npm run skill:guard
python -m unittest discover -s tests -v

# 3. Run Blender 5.3 headless CC0 compilers (writes strictly to ./out)
blender -b -X -Y --python-exit-code 1 -P foundry/openvdb_sdf_blockout.py -- \
  --preset cuirass --out-dir ./out/sdf --probe-python python --save-blend --require-pass

blender -b -X -Y --python-exit-code 1 -P foundry/midpoly_trimsheet_prop.py -- \
  --preset artillery_carriage --out-dir ./out/trimsheet --probe-python python --save-blend --require-pass

blender -b -X -Y --python-exit-code 1 -P foundry/cloth_sewing_garment.py -- \
  --garment coat_skirt --out-dir ./out/sewing --save-blend --require-pass

# 4. Stamp & audit pure-CC0 manifest
python gates/cc0_license_gate.py init-manifest --lib-dir ./out --out ./out/license_manifest.json
python gates/cc0_license_gate.py check-manifest --manifest ./out/license_manifest.json --require-pass
```

## Installing the Agent Skill

```bash
npx skills add ZenHG/blender-cc0-foundry --skill blender-upstream-foundry
```

See `LICENSING.md` for full three-track license boundaries before redistributing scripts or asset packs.
