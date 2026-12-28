#!/usr/bin/env node
// SPDX-License-Identifier: MIT
/**
 * 12 fps STEP Animation Post-Processor (enforce_stepped_gltf.mjs).
 * MIT License (zero bpy dependency).
 *
 * Blender's glTF exporter with `export_force_sampling=True` resamples stepped/constant
 * F-Curves into dense LINEAR keyframes, erasing stop-motion / miniature cadence.
 * This tool resamples targeted glTF animation samplers to a fixed FPS (default 12 fps) and
 * enforces `interpolation = "STEP"`, while preserving exact clip endpoints for loop closure.
 *
 * Usage:
 *   node gates/enforce_stepped_gltf.mjs --in ./out/raw.glb --out ./out/stepped.glb --fps 12
 *   node gates/enforce_stepped_gltf.mjs --in ./out/stepped.glb --check-only
 */

import fs from "node:fs";
import path from "node:path";
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { MeshoptDecoder, MeshoptEncoder } from "meshoptimizer";

function parseArgs(argv) {
  const args = {
    inPath: "",
    outPath: "",
    fps: 12,
    clipRegex: null,
    protectDirs: [],
    checkOnly: false,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const tok = argv[i];
    if (tok === "--in" && i + 1 < argv.length) {
      args.inPath = argv[++i];
    } else if (tok === "--out" && i + 1 < argv.length) {
      args.outPath = argv[++i];
    } else if (tok === "--fps" && i + 1 < argv.length) {
      args.fps = Number(argv[++i]);
    } else if (tok === "--clip" && i + 1 < argv.length) {
      args.clipRegex = new RegExp(argv[++i], "i");
    } else if (tok === "--protect-dir" && i + 1 < argv.length) {
      args.protectDirs.push(argv[++i]);
    } else if (tok === "--check-only") {
      args.checkOnly = true;
    } else if (tok === "-h" || tok === "--help") {
      console.log(
        "Usage: node gates/enforce_stepped_gltf.mjs --in <in.glb> [--out <out.glb>] [--fps 12] [--clip <regex>] [--protect-dir <seg>] [--check-only]",
      );
      process.exit(0);
    } else {
      throw new Error(`Unknown argument: ${tok}`);
    }
  }
  if (!args.inPath) {
    throw new Error("Missing required --in <path.glb>");
  }
  if (!args.checkOnly && !args.outPath) {
    throw new Error("Missing required --out <path.glb> (or pass --check-only)");
  }
  if (!Number.isFinite(args.fps) || args.fps <= 0 || args.fps > 120) {
    throw new Error(`Invalid --fps value: ${args.fps} (expected 0 < fps <= 120)`);
  }
  return args;
}

function matchesProtectedDir(filePath, protectDirs) {
  if (!protectDirs.length) return null;
  const norm = `${path.resolve(filePath).replaceAll("\\", "/").toLowerCase()}/`;
  for (const raw of protectDirs) {
    const seg = raw.replaceAll("\\", "/").toLowerCase().replace(/^\/+|\/+$/g, "");
    if (seg && norm.includes(`/${seg}/`)) {
      return seg;
    }
  }
  return null;
}

function readSamplerValues(inputAcc, outputAcc, interp) {
  const count = inputAcc.getCount();
  const stride = outputAcc.getElementSize();
  const times = new Float32Array(count);
  const values = new Float32Array(count * stride);
  const scratch = new Array(stride).fill(0);
  const isCubic = interp === "CUBICSPLINE";

  for (let i = 0; i < count; i += 1) {
    times[i] = inputAcc.getScalar(i);
    const outIdx = isCubic ? i * 3 + 1 : i;
    outputAcc.getElement(outIdx, scratch);
    for (let c = 0; c < stride; c += 1) {
      values[i * stride + c] = scratch[c];
    }
  }
  return { count, stride, times, values };
}

function sampleTrackAt(times, values, count, stride, t, isRotation, sourceWasStep) {
  const out = new Float32Array(stride);
  if (count <= 1 || t <= times[0]) {
    for (let c = 0; c < stride; c += 1) out[c] = values[c];
    return out;
  }
  if (t >= times[count - 1]) {
    const base = (count - 1) * stride;
    for (let c = 0; c < stride; c += 1) out[c] = values[base + c];
    return out;
  }

  let lo = 0;
  let hi = count - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (times[mid] <= t) lo = mid;
    else hi = mid;
  }

  const t0 = times[lo];
  const t1 = times[hi];
  const span = t1 - t0;
  const alpha = span > 1e-8 ? Math.max(0, Math.min(1, (t - t0) / span)) : 0;

  if (sourceWasStep) {
    const idx = alpha >= 1 - 1e-6 ? hi : lo;
    const base = idx * stride;
    for (let c = 0; c < stride; c += 1) out[c] = values[base + c];
    return out;
  }

  const b0 = lo * stride;
  const b1 = hi * stride;

  if (isRotation && stride === 4) {
    let dot = 0;
    for (let c = 0; c < 4; c += 1) dot += values[b0 + c] * values[b1 + c];
    const sign = dot < 0 ? -1 : 1;
    let magSq = 0;
    for (let c = 0; c < 4; c += 1) {
      const v = values[b0 + c] * (1 - alpha) + sign * values[b1 + c] * alpha;
      out[c] = v;
      magSq += v * v;
    }
    const mag = Math.sqrt(magSq);
    if (mag > 1e-12) {
      for (let c = 0; c < 4; c += 1) out[c] /= mag;
    } else {
      out[0] = 0;
      out[1] = 0;
      out[2] = 0;
      out[3] = 1;
    }
    return out;
  }

  for (let c = 0; c < stride; c += 1) {
    out[c] = values[b0 + c] * (1 - alpha) + values[b1 + c] * alpha;
  }
  return out;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const inAbs = path.resolve(args.inPath);
  if (!fs.existsSync(inAbs)) {
    throw new Error(`Input GLB not found: ${inAbs}`);
  }
  if (!args.checkOnly) {
    const hit = matchesProtectedDir(args.outPath, args.protectDirs);
    if (hit) {
      throw new Error(`Refusing to write output into protected directory '${hit}': ${args.outPath}`);
    }
  }

  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  const io = new NodeIO()
    .registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({ "meshopt.encoder": MeshoptEncoder, "meshopt.decoder": MeshoptDecoder });

  const doc = await io.read(inAbs);
  const root = doc.getRoot();
  const animations = root.listAnimations();
  const buffer = root.listBuffers()[0] ?? doc.createBuffer();

  const clipReports = [];
  let nonSteppedCount = 0;
  let samplersModified = 0;

  for (const anim of animations) {
    const name = anim.getName() || "(unnamed)";
    if (args.clipRegex && !args.clipRegex.test(name)) {
      continue;
    }

    const samplerPaths = new Map();
    for (const ch of anim.listChannels()) {
      const s = ch.getSampler();
      if (s && !samplerPaths.has(s)) {
        samplerPaths.set(s, ch.getTargetPath());
      }
    }

    const samplers = anim.listSamplers();
    let clipNonStepped = 0;
    let clipKeysBefore = 0;
    let clipKeysAfter = 0;

    for (const sampler of samplers) {
      const inputAcc = sampler.getInput();
      const outputAcc = sampler.getOutput();
      if (!inputAcc || !outputAcc) continue;

      const interp = sampler.getInterpolation();
      const origCount = inputAcc.getCount();
      clipKeysBefore += origCount;

      if (interp !== "STEP") {
        clipNonStepped += 1;
        nonSteppedCount += 1;
      }

      if (args.checkOnly) {
        clipKeysAfter += origCount;
        continue;
      }

      const targetPath = samplerPaths.get(sampler) ?? "";
      const isRotation = targetPath === "rotation";
      const { count, stride, times, values } = readSamplerValues(inputAcc, outputAcc, interp);
      const t0 = count > 0 ? times[0] : 0;
      const tEnd = count > 0 ? times[count - 1] : 0;
      const duration = Math.max(0, tEnd - t0);

      let newTimes;
      let newValues;

      if (count <= 1 || duration <= 1e-6) {
        newTimes = new Float32Array([t0]);
        newValues = new Float32Array(stride);
        for (let c = 0; c < stride; c += 1) newValues[c] = values[c] ?? 0;
      } else {
        const steps = Math.max(1, Math.round(duration * args.fps));
        const outCount = steps + 1;
        newTimes = new Float32Array(outCount);
        newValues = new Float32Array(outCount * stride);
        const sourceWasStep = interp === "STEP";
        for (let k = 0; k < outCount; k += 1) {
          const tk = k === steps ? tEnd : t0 + (duration * k) / steps;
          newTimes[k] = tk;
          const sample = sampleTrackAt(times, values, count, stride, tk, isRotation, sourceWasStep);
          newValues.set(sample, k * stride);
        }
      }

      const newIn = doc.createAccessor().setType("SCALAR").setArray(newTimes).setBuffer(buffer);
      const newOut = doc.createAccessor().setType(outputAcc.getType()).setArray(newValues).setBuffer(buffer);

      sampler.setInput(newIn);
      sampler.setOutput(newOut);
      sampler.setInterpolation("STEP");
      samplersModified += 1;
      clipKeysAfter += newTimes.length;

      if (inputAcc.listParents().length <= 1) inputAcc.dispose();
      if (outputAcc.listParents().length <= 1) outputAcc.dispose();
    }

    clipReports.push({
      clip: name,
      samplers: samplers.length,
      non_stepped_before: clipNonStepped,
      keys_before: clipKeysBefore,
      keys_after: clipKeysAfter,
    });
  }

  let outBytes = 0;
  let outAbs = null;
  if (!args.checkOnly) {
    outAbs = path.resolve(args.outPath);
    fs.mkdirSync(path.dirname(outAbs), { recursive: true });
    const bytes = await io.writeBinary(doc);
    outBytes = bytes.length;
    const tmp = `${outAbs}.tmp-${process.pid}`;
    fs.writeFileSync(tmp, bytes);
    fs.renameSync(tmp, outAbs);
  }

  const pass = args.checkOnly ? animations.length > 0 && nonSteppedCount === 0 : animations.length > 0;
  const report = {
    ok: true,
    pass,
    mode: args.checkOnly ? "check_only" : "enforce_stepped",
    fps: args.fps,
    input: inAbs.replaceAll("\\", "/"),
    output: outAbs ? outAbs.replaceAll("\\", "/") : null,
    output_bytes: outBytes || null,
    animations_total: animations.length,
    samplers_modified: samplersModified,
    non_stepped_found: nonSteppedCount,
    clips: clipReports,
  };

  console.log("@@JSON@@" + JSON.stringify(report));
  if (!pass) {
    process.exit(3);
  }
}

main().catch((err) => {
  console.error(`enforce_stepped_gltf FAIL: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
});
