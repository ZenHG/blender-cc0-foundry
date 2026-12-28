# Recipe: Replacing Procedural Trim Sheets via Material Maker (`matforge-mcp`)

`foundry/midpoly_trimsheet_prop.py` ships a deterministic NumPy 4-band 1K Trim Sheet (`steel_rivet`, `brass_trim`, `oak_timber`, `heraldry_plate`) so the Mid-Poly pipeline runs out of the box with zero external tools. When you want richer authored materials, swap those 3 PNG outputs (`trim_1k_basecolor.png`, `trim_1k_normal.png`, `trim_1k_orm.png`) with **Material Maker** (`RodZill4/material-maker`, MIT).

## 1. Format Rule (`.ptex` vs PNG/ORM)

- Material Maker saves **`.ptex`** JSON source graphs; Blender does **not** import `.ptex` natively.
- Always export 1024×1024 PNG textures for Blender:
  - `BaseColor` (`sRGB`)
  - `Normal` (`OpenGL +Y`, `Non-Color`)
  - `ORM` (`R=Ambient Occlusion`, `G=Roughness`, `B=Metallic`, `Non-Color`)

## 2. Verified MIT AI-Operable Bridges (Pick One)

- **`Poogni/matforge-mcp`** (`MIT`): Headless Godot TCP bridge exposing `build_graph`, `harvest_templates`, `render_showcase` (tiling seam check), and `render_node` (flat-output warning).
- **`dcc-mcp/dcc-mcp-material-maker`** (`MIT`): `.ptex` graph validator + native CLI exporter.
- Avoid `SS-360/materialpilot` until its raw `LICENSE` file is inspected (`NOASSERTION` on GitHub).

## 3. Trim-Band Layout Contract (Keep UVs Aligned)

Preserve the 4 horizontal bands (`256 px` tall each at `1024×1024`) with `>= 16 px` mip-bleed margins inside every band:

| Band | Normalized `V` Range | Slot | Material Notes |
| :---: | :---: | :--- | :--- |
| 0 | `[0.00, 0.25]` | `steel_rivet` | Forged metal + rivet row, high metallic (`~0.88`) |
| 1 | `[0.25, 0.50]` | `brass_trim` | Burnished moulding/bevels, high metallic (`~0.92`) |
| 2 | `[0.50, 0.75]` | `oak_timber` | Wood grain + plank seams, dielectric (`metallic = 0.0`) |
| 3 | `[0.75, 1.00]` | `heraldry_plate` | Neutral gray (`saturation <= 0.25`) so runtime faction tinting works cleanly |

After replacing the PNGs, re-run `gates/glb_probe.py <asset.glb> --pbr --require-pass` to confirm `orm_shared_materials >= 1`, `mirrored_bad_w_tris == 0`, and `forward_bad_w_tris == 0`.
