# blender-cc0-foundry

Engine-agnostic **Blender 5.3+ upstream modeling compilers**, **zero-`bpy` glTF 2.0 / MikkTSpace / CC0 license gates**, and a reusable **Agent Skill** (`skills/blender-upstream-foundry`) designed for cross-project reuse (Three.js, Godot, Unity, Unreal) and pure-`CC0-1.0` base-mesh libraries.

> **Status**: `v0.1.0` released; Blender 5.3 headless end-to-end checks and GitHub Actions CI are green.

## Why This Exists

Most public Blender AI/skill packs fall into one of two failure modes:

- Prompt-only skill collections with no executable geometry, deformation, or binary glTF gates.
- Mixed-license repositories blending `GPL-3.0` addons, `NOASSERTION` scripts, or non-commercial model outputs into asset bundles.

`blender-cc0-foundry` enforces strict **three-track isolation**:

| Directory | License | Runtime | Role |
| :--- | :--- | :--- | :--- |
| `foundry/` | **GPL-3.0** (`import bpy`) | Blender 5.3 headless | OpenVDB SDF blockouts, Mid-Poly + `WeightedNormal` + 1K Trim Sheet, native 2D Pattern Cloth Sewing, Shape-Key Joint Regressor, and rigged/node-only GLB deformation auditor |
| `gates/` | **MIT** (zero `bpy`) | Python (`numpy`/`scipy`) / Node 22+ | Binary glTF watertight & MikkTSpace `TANGENT.w = -1` probe, 12 fps `STEP` animation post-processor, Track-1 `CC0-1.0` SHA-256 manifest gate, and skill/API hygiene checker |
| `skills/` & `recipes/` | **MIT** (Markdown only) | Coding agents | Reusable `blender-upstream-foundry` Agent Skill (`SKILL.md <= 120L` + 4 deep references) and decoupled bridge recipes for upstream prebuilt tools (`linger-skydive`, `DeskDive`, `matforge-mcp`) |

Generated outputs (`.blend`, `.glb`, textures) produced by `foundry/` are **not** GPL-infected; Track-1 authored outputs carry `CC0-1.0` manifests verified by `gates/cc0_license_gate.py`.

## Layout

```text
blender-cc0-foundry/
├── foundry/                         # [GPL-3.0] Blender 5.3 headless bpy scripts
│   ├── _bpyx.py                     # Minimal context guards & atomic JSON writer
│   ├── openvdb_sdf_blockout.py      # Native OpenVDB Volume Grid SDF watertight blockouts
│   ├── midpoly_trimsheet_prop.py    # Mid-Poly + WeightedNormal + 1K 4-band Trim Sheet
│   ├── cloth_sewing_garment.py      # Native 2D Pattern Cloth Sewing (zero leg-bone weights)
│   ├── joint_regressor.py           # Shape-Key V(beta) -> EditBone pivot J(beta) regressor
│   └── audit_gltf_rig.py            # Strict 1.65x stretch, cloth-leg-zero & node-only auditor
├── gates/                           # [MIT] Zero-bpy CLI gates & validators
│   ├── glb_probe.py                 # Binary watertight, MikkTSpace w=-1, ORM & optional rig check
│   ├── enforce_stepped_gltf.mjs     # 12 fps STEP animation resampler (@gltf-transform)
│   ├── cc0_license_gate.py          # Track-1 pure-CC0 SHA-256 anti-pollution gate
│   └── skill_guard.mjs              # SKILL.md budget, link & Blender 5.3 API hygiene guard
├── skills/
│   └── blender-upstream-foundry/    # Installable Agent Skill (SKILL.md + 4 references)
├── recipes/                         # External integration guides (zero vendored upstream code)
│   ├── ds41-skydive-delegation.md   # DeepSeek-V4.1-Flash API + prebuilt Skydive runner routing
│   └── matforge-trimsheet-bridge.md # Material Maker headless Trim Sheet export bridge
├── tests/                           # Pure-Python unit tests & fixtures
├── .github/workflows/ci.yml         # GitHub Actions CI (zero-bpy gates & unit tests)
├── LICENSE.md                       # MIT text + path-based license scope map
├── LICENSE-MIT                      # MIT text for gates/skills/recipes/tests
├── LICENSE-GPL-3.0                  # Verbatim GNU GPL-3.0-only text for foundry/
├── LICENSING.md
└── package.json
```

## Quickstart (Local Prerequisites: Node >= 22, Python 3.10+ with `numpy`/`scipy`, Blender 5.3+)

```bash
# 1. Install zero-bpy JS dependencies for enforce_stepped_gltf.mjs
npm install

# 2. Run zero-Blender checks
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

See `LICENSING.md` for full dual-license boundaries before redistributing scripts or asset packs.
