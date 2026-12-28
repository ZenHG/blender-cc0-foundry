# SPDX-License-Identifier: GPL-3.0-only
"""Lightweight Blender 5.3 headless safety primitives for blender-cc0-foundry scripts.

Provides context guards that prevent silent Blender failures in background mode:
  - evaluable(objs): ensures hide_viewport meshes evaluate modifiers via depsgraph
  - editable_faces(objs): reveals hidden objects/faces before Edit Mode operators
  - image_nodes(tree): recursively traverses ShaderNodeTexImage across node groups
  - keep_settings(*groups): saves/restores RNA scalar settings in declaration order
  - tag / owns: explicit custom-property ownership tracking for idempotent re-runs
  - atomic_write_json / sha256_file: tamper-evident receipts and atomic disk swaps
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
from typing import Any, Iterable, Iterator

import bpy


def object_mode() -> None:
    """Safely switch active object back to OBJECT mode if currently in another mode."""
    active = bpy.context.view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def select_only(objs: Iterable[bpy.types.Object]) -> None:
    """Replace current selection with `objs` and make the first one active."""
    items = list(objs)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in items:
        o.select_set(True)
    bpy.context.view_layer.objects.active = items[0] if items else None


def resolve_object(name: str, expected_type: str | None = None) -> bpy.types.Object:
    """Look up a Blender object by exact name with explicit missing/type diagnostics."""
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise ValueError(f"object {name!r} not found in bpy.data.objects")
    if expected_type is not None and obj.type != expected_type:
        raise ValueError(f"object {name!r} must be {expected_type}, got {obj.type}")
    return obj


@contextlib.contextmanager
def keep_selection() -> Iterator[None]:
    """Preserve and restore view-layer selection and active object."""
    layer = bpy.context.view_layer
    prev_sel = [o for o in layer.objects if o.select_get()]
    prev_active = layer.objects.active
    try:
        yield
    finally:
        for o in layer.objects:
            o.select_set(o in prev_sel)
        if prev_active is not None and prev_active.name in layer.objects:
            layer.objects.active = prev_active


@contextlib.contextmanager
def revealed(objs: Iterable[bpy.types.Object]) -> Iterator[None]:
    """Temporarily unhide viewport visibility for objects, restoring exact flags on exit."""
    items = list(objs)
    prev = [(o, o.hide_viewport, o.hide_get()) for o in items]
    try:
        for o in items:
            o.hide_viewport = False
            o.hide_set(False)
        bpy.context.view_layer.update()
        yield
    finally:
        for o, hv, hs in prev:
            o.hide_viewport = hv
            o.hide_set(hs)
        bpy.context.view_layer.update()


@contextlib.contextmanager
def evaluable(objs: Iterable[bpy.types.Object]) -> Iterator[None]:
    """Ensure viewport-disabled objects evaluate modifiers instead of returning raw base meshes."""
    items = list(objs)
    disabled = [o for o in items if o.hide_viewport]
    try:
        for o in disabled:
            o.hide_viewport = False
        bpy.context.view_layer.update()
        active = {o.original for o in bpy.context.evaluated_depsgraph_get().objects}
        raw = [
            o.name
            for o in items
            if o not in active and (o.modifiers or getattr(o.data, "shape_keys", None))
        ]
        if raw:
            raise ValueError(
                f"modifiers cannot be evaluated on {raw}: enable their collection in the active view layer"
            )
        yield
    finally:
        for o in disabled:
            o.hide_viewport = True


@contextlib.contextmanager
def editable_faces(objs: Iterable[bpy.types.Object]) -> Iterator[None]:
    """Reveal hidden objects and mesh elements before Edit Mode operators (which silently skip them)."""
    items = list(objs)
    object_mode()
    layer = bpy.context.view_layer
    with keep_selection(), revealed(items):
        missing = [o.name for o in items if layer.objects.get(o.name) != o or not o.visible_get()]
        if missing:
            raise ValueError(f"cannot edit {missing}: enable their collection in the active view layer")
        select_only(items)
        hidden: list[tuple[bpy.types.Mesh, Any, list[bool]]] = []
        for me in {o.data for o in items if o.type == "MESH"}:
            for part in (me.vertices, me.edges, me.polygons):
                flags = [False] * len(part)
                part.foreach_get("hide", flags)
                if any(flags):
                    hidden.append((me, part, flags))
                    part.foreach_set("hide", [False] * len(part))
        try:
            yield
        finally:
            object_mode()
            for me, part, flags in hidden:
                part.foreach_set("hide", flags)
                me.update()


@contextlib.contextmanager
def keep_settings(*groups: tuple[Any, str]) -> Iterator[None]:
    """Temporarily mutate RNA scalar fields and restore them in declaration order."""
    saved: list[tuple[Any, list[tuple[str, Any]]]] = []
    for owner, names in groups:
        fields = [name for name in names.split() if name]
        saved.append((owner, [(f, getattr(owner, f)) for f in fields]))
    try:
        yield
    finally:
        for owner, pairs in saved:
            for f, val in pairs:
                setattr(owner, f, val)


def image_nodes(tree: bpy.types.NodeTree | None, _seen: set[bpy.types.NodeTree] | None = None) -> Iterator[bpy.types.Node]:
    """Yield every Image Texture node in a shader tree, recursing safely into node groups."""
    seen = _seen if _seen is not None else set()
    if tree is None or tree in seen:
        return
    seen.add(tree)
    for node in tree.nodes:
        if node.type == "TEX_IMAGE":
            yield node
        elif node.type == "GROUP":
            yield from image_nodes(node.node_tree, seen)


def tag(block: bpy.types.ID, tool: str) -> None:
    """Stamp explicit ownership metadata on generated datablocks for safe idempotent re-runs."""
    block["_bcf_created_by"] = f"{tool}:{block.name}"


def owns(block: bpy.types.ID | None, tool: str) -> bool:
    """Return True iff `block` was previously stamped by `tool`."""
    if block is None:
        return False
    val = block.get("_bcf_created_by")
    return isinstance(val, str) and val.startswith(f"{tool}:")


def sha256_file(path: str) -> str:
    """Compute SHA-256 hex digest of a file without loading large binaries into RAM."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(path: str, payload: dict[str, Any]) -> str:
    """Write formatted JSON via temp file + os.replace so partial writes never corrupt receipts."""
    abs_path = os.path.abspath(path)
    parent = os.path.dirname(abs_path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_path, abs_path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
    return abs_path
