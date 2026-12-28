# Tool x AI-Operability Pairing Matrix, 4-Group Routing & Verified MCP / Skill Stack

Reference for `blender-upstream-foundry`. Solves the **"tool installed, AI still cannot operate it"** gap by pairing every screened Blender 5.3 / procedural-material / rigging tool with its verified MCP server, headless CLI, Agent Skill, or prebuilt Skydive-class desktop runner, and defines an explicit **4-Group Execution Routing** split for DeepSeek-V4.1-Flash API + 12 GB VRAM workstations (audited at GitHub metadata, license, structure, and commit level as of 2026-12-28).

> **Verification Discipline**: Repo `stars` never substitute for license inspection or local testing. Items marked `[verify locally]` have not been executed on Windows + Blender 5.3 + 12 GB VRAM. Repos whose GitHub SPDX field returned `NOASSERTION` require opening their raw `LICENSE` file before commercial or open-source adoption.

## 1. Three AI-Operability Tiers

Route each tool to the operator best suited for it instead of forcing an LLM to click GUI widgets:

- **Tier A1 (AI-Native · Headless CLI / Typed MCP / Structured Skill)**: Expose directly to coding agents with deterministic validation and low token overhead.
- **Tier A2 (Scriptable Python API · Wrapper Required)**: No mature standalone MCP/Skill yet; wrap key actions in a small headless `bpy` script or invoke through a typed MCP.
- **Tier A3 (GUI-First · Human Polish or Skydive Complement)**: Keep enabled for human LookDev/topology tweaking; give coding agents an orthogonal headless substitute, and route non-API external GUIs or read-only UI pointers to a Skydive-class agent backed by cloud vision API.

## 2. Recommended Minimal AI-Ready Stack (Avoid Tool Bloat)

Do not mount overlapping mega-skill packs or multiple raw-Python Blender servers simultaneously. Start with at most **one** bridge per role, and keep final export/baking/QA on deterministic headless scripts:

1. **Blender Live Control (Optional, Typed & Safe)** -> `HoldMyBeer-gg/blenderwright` (`MIT`, v3.1.1+, 2026-11-23): signed local socket, **raw Python OFF by default**, hundreds of typed tools, works with Claude / Codex / Cursor / Ollama / llama.cpp `[verify locally on Blender 5.3]`.
2. **Material Maker Trim Sheet / PBR Engine (Headless)** -> `Poogni/matforge-mcp` (`MIT`, 2026-12-21) OR `dcc-mcp/dcc-mcp-material-maker` (`MIT`, 2026-12-26). See `recipes/matforge-trimsheet-bridge.md`.
3. **CC0 Asset & Quadruped/Humanoid Motion Finder** -> `Rare-Works/game-assets` (`MIT`, v0.86.0, 2026-12-28), paired directly with `Mesh2Motion/mesh2motion-assets` (`CC0-1.0`, 2026-11-30).
4. **Hero Organic Quad Retopology Skill** -> `AidenZhao/QuadLoom` (`MIT`, v0.1.0, `arXiv:2612.09587`, 2026-12-08): multi-role skill (`roles/{planner,executor,critic,common}.md` + `scripts/`). **Naming collision warning**: do NOT install `CloudyTabzy/QuadLoom` (`GPL-3.0`, Rust remesher) by mistake.
5. **Auto-Rig / Cross-Morphology Pipeline References** -> `Octonove/octorig-studio` (`MIT`, 2026-12-27) and `MacWulf/3dmodelingstack` (`MIT`, Stack3D 0.11.0 beta, 2026-12-26) `[verify locally]`.

## 3. Tool x AI-Skill / MCP / CLI Pairing Matrix

| Upstream Tool | Tier | AI Control Surface (Skill / MCP / CLI) | License & Audit Status | Operational Verdict & Caveats |
| :--- | :---: | :--- | :--- | :--- |
| **Material Maker** (Trim Sheet / procedural PBR) | **A1** | **`Poogni/matforge-mcp`** (no-UI Godot TCP bridge: `build_graph`, `harvest_templates`, `render_showcase` seam check, `render_node` flat-output warning)<br>**`dcc-mcp/dcc-mcp-material-maker`** (`.ptex` graph validation + native CLI export)<br>Secondary: `Tigertycoon/material-maker-mcp` (Godot-focused) | All three **MIT** (2026-12 active)<br>Caution: `SS-360/materialpilot` is **`NOASSERTION`** | **Top Pick for Trim Sheets**: prefer `matforge-mcp` or `dcc-mcp-material-maker` over `materialpilot` until license verified; always export PNG/ORM sets to Blender (`.ptex` is source graph, not Blender-importable) `[verify locally]`. |
| **Blender 5.3 Core** (glTF / GN / OpenVDB / Cycles) | **A1** | Headless `blender -b -X -Y --python-exit-code 1 -P <script>` + `foundry/*.py` + `blender-upstream-foundry`; optional live **`HoldMyBeer-gg/blenderwright`** | `blenderwright`: **MIT** (raw Python off by default)<br>`ahujasid/mcp-for-blender`: **GPL-3.0**<br>`mifsopo1/MifBlender`: **`NOASSERTION`** | **Primary Execution Backbone**: use headless scripts for repeatable builds/QA; if live viewport assist is needed, prefer `blenderwright` (`MIT`, signed socket) over raw-exec servers `[verify locally on 5.3]`. |
| **CC0 Models & Animations** (Quaternius / TextureCan / Poly Pizza / Mesh2Motion) | **A1** | **`Rare-Works/game-assets`** MCP (search, preview, license check, auto-credits, place into Blender) + **`Mesh2Motion/mesh2motion-assets`** | `game-assets`: **MIT**<br>`mesh2motion-assets`: **CC0-1.0** (`mesh2motion-app`: `NOASSERTION`) | **Major Track-1 CC0 Upgrade**: adds verified CC0 humanoid & quadruped animations (fills the gap where Adobe Mixamo raw redistribution is prohibited). |
| **QuadLoom** (Hero organic quad retopo) | **A1** | **`AidenZhao/QuadLoom`** Agent Skill (`skills/quadloom/{SKILL.md, roles/, scripts/}`) | **MIT** (distinct from `CloudyTabzy/QuadLoom` **GPL-3.0**) | **Reserve for CC0 / Hero Bases**: multi-role planner/executor/critic loop; slow per asset (do not spend on static props). |
| **UniRig + TRELLIS.2** (Auto-rig & AI rigid parts) | **A1/A2** | **`Octonove/octorig-studio`** (`octorig rig`: 52-bone + 6 clips over MCP; includes seam-crack reduction fix)<br>**`MacWulf/3dmodelingstack`** (local MCP: TRELLIS.2 -> Blender -> UniRig -> Godot)<br>Watch: `drjzlyan/blender-skill` (bundled MIT MCP + TRELLIS.2) | All three **MIT** (2026-11/12 active) | **Slot Reference Implementations**: compare against target runtime clip/bone contract and strict `1.65x` stretch + `cloth-leg-zero` gates before adoption `[verify Windows & 12 GB VRAM locally]`. |
| **Rigify** (Custom CC0 / quadruped control rig) | **A2** | Built-in `bpy` metarig scripts + watch **`choisam4u-creator/bonewright`** (0-token deterministic skeleton/silhouette/medial-axis Rigify rig; CI `ruff` + `CodeQL` + tests, v0.3.1 2026-12-27) | `bonewright`: **`NOASSERTION`** (inspect raw `LICENSE` first) | **Check Before Dismissing by Stars**: `bonewright` has active CI and deterministic non-LLM flow; audit its `LICENSE` and Blender 5.3 compatibility before adopting `[verify locally]`. |
| **MPFB2** (Parametric CC0 humanoid generator) | **A2** | Python-scriptable addon API; workflow ref: **`0xAkashic/zack-d-films-skill`** (`MIT`, MPFB2 + Cycles + gate-stills QA)<br>Head-fit MCP: `VGCLUB/facefit-mpfb` (**GPL-3.0**, isolate) | `makehumancommunity/mpfb2`: GitHub **`NOASSERTION`** (check addon vs CC0 base-asset split) | **Core Track-1 Base Source**: test Blender 5.3 compatibility first; fallback is exporting CC0 base `.blend` from Blender 4.2 LTS into 5.3 `[verify locally]`. |
| **Bool Tool** (Quick GUI booleans) | **A3** | No dedicated Skill needed; **AI substitute**: headless `BOOLEAN solver='MANIFOLD'` or GN `MeshToSDFGrid` / `SDFGridBoolean` | Extensions market (free) | Keep for human blocking only; AI always uses headless `MANIFOLD` or SDF nodes. |
| **LoopTools / EdgeFlow** (Edge-loop cleanup) | **A3** | **AI substitute**: Blender 5.3 core `Relax / Curve / Fit Edge Loops` or `AidenZhao/QuadLoom` | `EdgeFlow`: **GPL-3.0** (last push 2025-05-11) | Verify `EdgeFlow` against Blender 5.3 `PropertyGroup.name` read-only breaking change `[verify locally]`. |
| **ND / Hard-Surface Toolkit** | **A3** | **AI substitute**: parametric Geometry Nodes primitives (e.g., `Dangry98/ND-Primitives`) & headless `Bevel + WeightedNormal` | `hugemenace/nd`: **`NOASSERTION`** (last push 2026-07-22) | Do not bake third-party addon custom properties into Track-1 CC0 `.blend` files. |
| **Node Wrangler / Mio3 UV / fSpy** | **A3** | **AI substitute**: headless PBR/ORM shader builders, procedural Trim UV projection (`foundry/midpoly_trimsheet_prop.py`), scripted ortho cameras | Free / GPL (GUI-focused) | Excellent human productivity tools; never ask LLMs to drive them via mouse/UI screenshots (use read-only Tutor annotation only). |

## 4. High-Leverage 4-Group Execution Routing (Explicit `DeepSeek-V4.1-Flash` API + Skydive Split)

Use benchmark evidence (`https://realtimeagents.org/skydive-index/` & `RealtimeAgents/awesome-skydive-agents`, `CC0-1.0`, tracking 166+ agents & 6 realtime benchmarks) instead of star counts:
- On `Realtime-Bench 1.5`, `Pranjal2041/FlashCUA` + `DeepSeek-V4.1-Flash-1214` achieved `46.7% Pass@1` at `0.94 s/step` (matching official OpenAI Skydive at `2.3x` faster step latency, vs `11.1%` for `Freefall`).
- On `simplexai-labs/linger-skydive`'s reproducible 4-suite 691-item harness (`pnpm bench`, identical `Qwen4-35B-A3B` `UD-Q4_K_XL` endpoint, Wilson 95% CI + paired McNemar), `Linger Skydive v0.3.1` scored **66.5% (`OSWorld-G Full-564`, Refusal 75.9%) / 32.0% (`ScreenSpot-Pro 4K`) / 88.2% (`SkydiveCapBench v0.1`) / 259.2 (`Skydive-Arena 13`)** vs `Freefall`'s **16.5% / 1.0% / 23.5% / 0.0** (author-run benchmark; independent Windows verification `[verify locally]`).

### Hardware Invariant for `DeepSeek-V4.1-Flash`
- `DeepSeek-V4.1-Flash` (`MIT`, native vision, 1M context) totals `552B` MoE + `196B` Engram (`~510 GB` original weights; `122-140 GB` RAM even at 1-bit GGUF).
- **Never** run it via NVMe SSD streaming on a `12 GB VRAM + 32 GB RAM` workstation (drops to ~3-6 tok/s and collides with ComfyUI/Cycles VRAM). **Always invoke `DeepSeek-V4.1-Flash` via cloud BYOK API (0 GB local VRAM)**; reserve local `7B-9B` VLMs (e.g., `Qwen3.5:9B`) strictly for offline/private fallback run **serially** with 3D GPU jobs.

### Verified Skydive Runner Selection & Absorbed CUA Engineering Patterns (`simplexai-labs/linger-skydive`)

Consume upstream **prebuilt release archives** verified against `SHA256SUMS.txt` instead of maintaining forks (see `recipes/ds41-skydive-delegation.md`):

| Runner (License) | OS Coverage | Best Role in Group B | Caveat / Isolation Rule |
| :--- | :--- | :--- | :--- |
| **`simplexai-labs/linger-skydive`** (`MIT` standalone core/cli/native; host desktop app `linger` is **non-MIT Linger Open Source License** — use standalone MIT only) | **Windows** (native Rust `skydive-helper` + Named Pipes + `WDA_EXCLUDEFROMCAPTURE` HUD) & **macOS** (Swift); **no Linux native helper** | **Windows High-Precision Grounding & Background Browser Runner** (official prebuilt `win32-x64.zip` + `linger-skydive mcp` + BYOK `norm1000`) | Note: `v0.3.5` prebuilt precedes `norm1000` 1-shot calibration (`5104cc66`); custom 3D viewports still break GUI clickers `[verify locally]`. |
| **`lymvista/DeskDive`** (`Apache-2.0`) | **Win / Linux / macOS** (Rust `~15-19 MiB`) | **Cross-OS (Win+Linux) Daily Runner & Coding-Agent MCP** (`run`/`plan`/`guide`, `blocked_apps`/`only_apps`) | Prefer on Linux or when single-binary zero-compile footprint is needed `[verify locally]`. |
| **`web-casa/divemakeup`** (`Apache-2.0`) | **Win / Linux / macOS** (Go `~30 MB`) | **Read-Only Tutor Annotations & Action Audit Logs** (MCP 2.0) | Best default for B3 screen pointers with replayable audit trail `[verify locally]`. |
| **`Pranjal2041/FlashCUA`** (`Apache-2.0`) | Linux-first (Windows `[verify locally]`) | **Latency Benchmark Reference** (`deepseek/` profile, `0.94 s/step` on `Realtime-Bench 1.5`) | Validate Windows actuation parity before replacing `DeskDive` / `linger-skydive`. |
| **`jamesstringer90/appsandbox`** (`MIT`) | Win 11 Home / macOS (GPU-PV DX12/Vulkan/DLSS) | **Write-Task VM Isolation** | Encloses B1/B2 write actions so agents cannot hijack host cursor or touch read-only dirs. |

**Five Engineering Patterns Absorbed from `linger-skydive` Source (Apply Across Group B / QA Harnesses)**:
1. **Gated 2-Stage 4K ROI Grounding**: Trigger Stage-2 1:1 crop refinement ONLY when (a) display downscaling exceeds `1.15x` or source edge `> 2560 px`, (b) no high-confidence AX/UIA hit exists, (c) non-motion turn, AND (d) single-target click goal with no prior task actions or active Slow plan — avoids paying 4K zoom latency on 720p/1080p frames and prevents stateless ROI from hijacking multi-step sub-clicks.
2. **Background Playwright Worker Pool + Strict SSRF / DNS Rebinding Guard**: Route authenticated web portals (B2) into background headless Playwright contexts (never stealing the host cursor), while blocking private/loopback IPv4/IPv6 (`localhost.`, `::ffff:`, `64:ff9b:` NAT64, `2002:` 6to4, `169.254.169.254`) and post-DNS-resolution private rebinding. Note: upstream pool omits persistent login cookies (`storageState`) and download listeners by default; wrap with `launchPersistentContext(..., { acceptDownloads: true })` or run inside `App Sandbox`.
3. **Progress-Aware Stall & Near-Point Jitter Guard (`NearPointClickWindow`)**: Compute post-action frame luma delta (`< 0.001` = zero visual progress); wake Slow-gear reflection or abort after `3` consecutive no-progress clicks within `<= 12` `norm1000` radius or `4` consecutive zero-progress GUI steps.
4. **Unified `norm1000` BYOK Coordinates + 3-Sample Coordinate Sanity Gate**: Normalize cloud BYOK VLM coordinates to `[0..1000]` with 1-shot calibration and run a 3-sample pixel regression check after any prompt/coordinate change (catches DPI/aspect-ratio leakage).
5. **Self-Excluding Capture & Protected-App Hard Blocklist**: Require `WDA_EXCLUDEFROMCAPTURE` (Windows) / self-excluding capture so HUD overlays never corrupt VLM vision, extend read-only AX freshness via lightweight `ax.verified` proofs without confusing read hints with native actuation, and hard-block OS Settings, Control Panel, password managers, and shells.

### 4-Group Division of Labor

| Group | Operator / Engine | Owned Scope | Hard Boundary (Never Do) |
| :--- | :--- | :--- | :--- |
| **Group A · Primary Architect & Headless Compiler** | Primary coding agent + Repo MCP + Tier A1 MCPs (`blenderwright`, `matforge-mcp`, `game-assets`) | System architecture, headless Blender 5.3 Python compilers (`foundry/*.py`), runtime/glTF contracts, Git PRs | Do not click external non-API GUIs manually or waste top-tier reasoning tokens on bulk review screening |
| **Group B · `DeepSeek-V4.1-Flash` API + Skydive Desktop & Vision Critic** | **`DeepSeek-V4.1-Flash` API (0 GB local VRAM)** driving prebuilt **`linger-skydive`** (`MIT` standalone), **`DeskDive`**, **`divemakeup`**, or **`FlashCUA`**, isolated in **`App Sandbox`** for write tasks | **Explicitly delegated B1-B4 tasks only**; outputs must land strictly inside gitignored `./out/` | **Never** model, sculpt, or paint weights inside Blender viewports; **never** touch protected source/asset trees, read-only ComfyUI dirs, or password managers; **never** adopt the non-MIT `linger` desktop host license |
| **Group C · Local 12 GB VRAM GPU Foundry** | Local GPU running ComfyUI (`Pixal3D`, `TRELLIS.2` FP8), Cycles OptiX baking, `PartCrafter`/`SwiftTailor`/`UniRig`, hardware E2E | Heavy 3D generation, OptiX baking, local rigging inference, real-GPU rendering (safe to run concurrently with Group B cloud DS 4.1 API) | Never run concurrent local 7B-9B vision CUA + ComfyUI/Cycles on 12 GB VRAM (OOM risk) |
| **Group D · Deterministic QA & License Gatekeepers** | Zero-LLM scripts: `gates/glb_probe.py --pbr`, `foundry/audit_gltf_rig.py`, `gates/enforce_stepped_gltf.mjs`, `gates/cc0_license_gate.py`, `npm run skill:guard` | Binary MikkTSpace `w=-1`, watertightness, `<=1.65x` stretch, `cloth-leg-zero`, `CC0-1.0` SHA-256 anti-pollution, CI pass/fail exit codes | Never override a failing exit code with subjective LLM sign-off |

### Explicit Task Delegation Declarations (Mandatory Routing Tags)

- **`[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` (B1 · Non-API Desktop Tools)**: GUI-only third-party apps lacking CLI/MCP (e.g., `ActorCore AccuRIG` auto-rig export, legacy converters). Run inside `App Sandbox` or with `only_apps`/`blocked_apps` enabled, exporting solely into `./out/`.
- **`[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` (B2 · Authenticated Web Asset Portals)**: Browser portals requiring login/interactive settings (e.g., Mixamo web downloads strictly pinned to `FBX Binary / Without Skin / 30fps / Keyframe Reduction=none`). Keep non-CC0 downloads outside Track-1 `CC0-1.0` libraries.
- **`[DELEGATE -> DS4.1 + Skydive · Guide/Tutor Read-Only]` (B3 · Tier A3 Blender UI Pointers)**: Read-only click-through screen annotation highlighting buttons/modifiers in `Node Wrangler`, `Mio3 UV`, `EdgeFlow`, `ND`, or `Cloth Sewing` — zero clicks, zero file writes.
- **`[DELEGATE -> DS4.1 API · Vision Critic (No Skydive)]` (B4 · High-Frequency Multi-View QA Screening)**: Direct cloud vision API calls (no mouse/keyboard agent) to pre-screen 4-views, contact sheets, gameplay-px strips, and `AidenZhao/QuadLoom` Critic rounds (respecting 2-round stop-loss).

## 5. Watchlist / Out-of-Scope Alternatives

- **`wrong-nebula/sculta`** (`GPL-3.0`, 2026-12): compact pure-Rust B-rep modeling engine + CLI + MCP server. Useful reference for parametric CAD/B-rep hard-surface ideas, but **GPL-3.0** and not a drop-in replacement for Blender UV/Rig/PBR pipelines.
- **`korpus91/tool-manuals`** (read-only API reference corpus for Blender Python 5.2, Material Maker, MPFB): verify repository license before bundling or indexing into any internal MCP.
- **`NOASSERTION` License Hygiene**: Treat `NOASSERTION` as **unverified** until reading the full `LICENSE` text; never commit unverified-license scripts or weights into Track-1 pure-CC0 open-source libraries.

## 6. Admission Rule for Any New Tool / MCP / Skill

1. **License Check**: Confirm SPDX (`MIT` / `Apache-2.0` / `BSD-3-Clause-Clear` / `CC0-1.0`); isolate `GPL-3.0` tools from commercial/CC0 asset repositories.
2. **Operability Check**: Verify typed CLI/MCP contract or clean `bpy` headless entrypoint (or explicit Group B Skydive delegation boundary for non-API GUIs).
3. **5.3 + 12 GB Smoke Test**: Confirm compatibility with Blender 5.3 (`PropertyGroup.name` read-only, no removed `.use_auto_smooth` / `ShaderNodeSeparateRGB`) and `<= 11.5 GB` VRAM headroom on 12 GB GPUs.
4. **Same QA Bar**: Outputs must pass `gates/glb_probe.py --pbr`, `foundry/audit_gltf_rig.py --require-pass`, and `gates/cc0_license_gate.py` (apply 2-round stop-loss on failures).
