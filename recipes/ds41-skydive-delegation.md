# Recipe: DeepSeek-V4.1-Flash API + Prebuilt Skydive Delegation (Zero Vendored Code)

This recipe explains how to connect external Skydive-class desktop agents (consuming upstream **prebuilt releases** instead of maintaining forks) to the 4-group workflow defined in `skills/blender-upstream-foundry`.

## 1. Why Cloud BYOK API (0 GB Local VRAM)

`DeepSeek-V4.1-Flash` (`MIT`, native vision) totals `552B` MoE + `196B` Engram (~510 GB raw weights). Do **not** run it via SSD streaming on consumer `12 GB VRAM + 32 GB RAM` machines — it stalls throughput and competes with ComfyUI / Cycles OptiX baking. Always call it over an OpenAI-compatible cloud endpoint so **Group B (cloud vision/desktop)** and **Group C (local GPU 3D foundry)** run in parallel with zero VRAM contention.

## 2. Recommended Prebuilt Runners (Verify Upstream Checksums Before Running)

| OS | Preferred Prebuilt Runner | License | Best Role |
| :--- | :--- | :--- | :--- |
| Windows | `simplexai-labs/linger-skydive` standalone release archive (`win32-x64.zip` + `SHA256SUMS.txt`) — **never bundle the non-MIT host desktop app `linger`** | MIT | High-precision `norm1000` grounding, `WDA_EXCLUDEFROMCAPTURE` read-only Guide HUD, background Playwright pool (`@linger-skydive/core`) |
| Windows / Linux / macOS | `lymvista/DeskDive` | Apache-2.0 | Cross-OS daily runner with `run`/`plan`/`guide` modes and `blocked_apps` / `only_apps` boundaries |
| Windows / Linux / macOS | `web-casa/divemakeup` | Apache-2.0 | Default read-only Tutor annotations with replay timeline and audit logs |
| Windows 11 Home / macOS | `jamesstringer90/appsandbox` | MIT | GPU-PV VM isolating B1/B2 write actions from host cursor and read-only directories |

### Verify Official Checksum (PowerShell Example)

```powershell
# Download both the release zip and SHA256SUMS.txt from:
#   https://github.com/simplexai-labs/linger-skydive/releases/latest
$zip = "linger-skydive-v0.3.5-win32-x64.zip"
$expected = (Select-String -Path .\SHA256SUMS.txt -Pattern ([regex]::Escape($zip))).Line.Split()[0]
$actual = (Get-FileHash -Algorithm SHA256 -Path .\$zip).Hash.ToLowerInvariant()
if ($actual -ne $expected.ToLowerInvariant()) { throw "SHA-256 mismatch!" }
Write-Host "Verified OK: $actual" -ForegroundColor Green
```

## 3. Explicit B1–B4 Delegation Tags

- `[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` **(B1)**: Non-API desktop tools (e.g., `ActorCore AccuRIG` export). Sandbox outputs solely into `./out/`.
- `[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` **(B2)**: Authenticated web portals (e.g., Mixamo `FBX Binary / Without Skin / 30fps / Keyframe Reduction=none`). Keep non-CC0 downloads strictly outside Track-1 `CC0-1.0` libraries.
- `[DELEGATE -> DS4.1 + Skydive · Guide/Tutor Read-Only]` **(B3)**: Read-only click-through screen annotation for Tier A3 Blender GUI add-ons (`Node Wrangler`, `Mio3 UV`, `EdgeFlow`, `ND`).
- `[DELEGATE -> DS4.1 API · Vision Critic (No Skydive)]` **(B4)**: Direct cloud vision pre-screening of 4-view turntables and gameplay-size strips (no mouse/keyboard agent; respect 2-round stop-loss).

## 4. Safety Hard Rules

1. Keep `guide`/`Tutor` read-only mode as default; require explicit VM isolation (`App Sandbox`) or `blocked_apps`/`blocked_regions` before enabling write actions.
2. Never use GUI agents to model, sculpt, or paint skin weights inside Blender viewports.
3. Pass every exported asset through `gates/glb_probe.py <asset.glb> --pbr --require-pass` and `foundry/audit_gltf_rig.py <asset.glb> --require-pass` before accepting.
