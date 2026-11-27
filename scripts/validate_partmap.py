"""Validate transformer GLB, part-map JSON, and backend asset registry alignment."""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.assets.transformer import build_transformer_asset  # noqa: E402

DEFAULT_GLB = ROOT / "frontend" / "public" / "models" / "transformer.glb"
DEFAULT_PARTMAP = ROOT / "frontend" / "public" / "models" / "transformer.partmap.json"


def parse_glb_json(glb_path: Path) -> tuple[dict, int]:
    """Read GLB binary header and return (JSON chunk dict, file_size_bytes)."""
    raw = glb_path.read_bytes()
    if len(raw) < 20:
        raise ValueError(f"Invalid GLB file (too small): {glb_path}")
    magic, version, _length = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67:
        raise ValueError(f"Invalid GLB magic: {magic:#x}")
    if version != 2:
        raise ValueError(f"Unsupported glTF version: {version}")
    chunk_len, chunk_type = struct.unpack_from("<II", raw, 12)
    if chunk_type != 0x4E4F534A:
        raise ValueError(f"First GLB chunk is not JSON: {chunk_type:#x}")
    json_bytes = raw[20 : 20 + chunk_len]
    return json.loads(json_bytes.decode("utf-8")), len(raw)


def count_triangles(gltf: dict) -> int:
    """Count total triangles across all glTF mesh primitives."""
    accessors = gltf.get("accessors", [])
    total = 0
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            mode = prim.get("mode", 4)
            if mode != 4:
                continue
            if "indices" in prim:
                total += int(accessors[prim["indices"]].get("count", 0)) // 3
            elif "POSITION" in prim.get("attributes", {}):
                total += int(accessors[prim["attributes"]["POSITION"]].get("count", 0)) // 3
    return total


def scene_mesh_node_names(gltf: dict) -> set[str]:
    """Return all mesh-bearing node names reachable from the default scene."""
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if not scenes:
        return set()
    scene_idx = gltf.get("scene", 0)
    roots = scenes[scene_idx].get("nodes", [])
    result: set[str] = set()

    def walk(idx: int) -> None:
        node = nodes[idx]
        if "mesh" in node and "name" in node:
            result.add(str(node["name"]))
        for ch in node.get("children", []):
            walk(ch)

    for r in roots:
        walk(r)
    return result


def validate(glb_path: Path = DEFAULT_GLB, partmap_path: Path = DEFAULT_PARTMAP) -> int:
    """Validate GLB, part-map JSON, and registry part IDs. Returns exit code."""
    gltf, file_size = parse_glb_json(glb_path)
    tri_count = count_triangles(gltf)
    glb_scene_meshes = scene_mesh_node_names(gltf)

    partmap = json.loads(partmap_path.read_text(encoding="utf-8"))
    map_parts = partmap.get("parts", [])

    asset = build_transformer_asset()
    registry_ids = [p.id for p in asset.parts]
    registry_set = set(registry_ids)

    map_ids: list[str] = []
    procedural_parts: list[str] = []
    decorative_parts: list[str] = []
    missing_meshes_in_glb: list[tuple[str, str | None]] = []
    invalid_clones: list[tuple[str, str]] = []
    invalid_decorative: list[str] = []
    referenced_glb_names: set[str] = set()

    for entry in map_parts:
        pid = str(entry["id"])
        map_ids.append(pid)
        node_name = entry.get("nodeName")
        is_proc = bool(entry.get("procedural"))
        is_dec = bool(entry.get("decorative"))
        clone_of = entry.get("cloneOf")

        if is_dec:
            decorative_parts.append(pid)
            if entry.get("monitored", True) is not False or pid in registry_set:
                invalid_decorative.append(pid)

        if is_proc:
            procedural_parts.append(pid)
            if clone_of is not None and str(clone_of) not in glb_scene_meshes:
                invalid_clones.append((pid, str(clone_of)))
            continue

        if not node_name:
            missing_meshes_in_glb.append((pid, node_name))
            continue
        referenced_glb_names.add(str(node_name))
        if str(node_name) not in glb_scene_meshes:
            missing_meshes_in_glb.append((pid, str(node_name)))

    map_set = set(map_ids)
    dec_set = set(decorative_parts)
    registry_not_in_map = [pid for pid in registry_ids if pid not in map_set]
    map_not_in_registry = [pid for pid in map_ids if pid not in registry_set and pid not in dec_set]
    stray_glb_meshes = sorted(glb_scene_meshes - referenced_glb_names)

    print("=== TwinGuard Part-Map Validation ===")
    print(f"GLB file         : {glb_path.relative_to(ROOT)} ({file_size:,} bytes / {file_size / (1024*1024):.2f} MiB)")
    print(f"Total triangles  : {tri_count:,}")
    print(f"Registry parts   : {len(registry_ids)}")
    print(f"Part-map entries : {len(map_ids)} (procedural: {len(procedural_parts)}, decorative: {len(decorative_parts)})")
    print(f"GLB scene meshes : {len(glb_scene_meshes)}")
    print()

    print(f"{'Part ID':<20} | {'Registry':<8} | {'Part-Map':<8} | {'GLB / Clone':<16} | Status")
    print("-" * 80)
    all_ids = list(dict.fromkeys([*registry_ids, *map_ids]))
    map_by_id = {str(e["id"]): e for e in map_parts}
    for pid in all_ids:
        in_reg = "YES" if pid in registry_set else ("DECOR" if pid in dec_set else "NO")
        in_map = "YES" if pid in map_set else "NO"
        entry = map_by_id.get(pid, {})
        node_name = entry.get("nodeName")
        clone_of = entry.get("cloneOf")
        if entry.get("procedural"):
            src = f"clone:{clone_of}" if clone_of else "procedural"
            src_ok = clone_of is None or str(clone_of) in glb_scene_meshes
        elif node_name and str(node_name) in glb_scene_meshes:
            src = str(node_name)
            src_ok = True
        else:
            src = str(node_name or "-")
            src_ok = False
        reg_ok = (pid in registry_set) or (pid in dec_set and pid not in invalid_decorative)
        status = "OK" if (reg_ok and in_map == "YES" and src_ok) else "MISMATCH"
        print(f"{pid:<20} | {in_reg:<8} | {in_map:<8} | {src:<16} | {status}")

    print()
    print("Registry part IDs with no entry in part-map :", registry_not_in_map or "None")
    print("Part-map entries missing in GLB             :", missing_meshes_in_glb or "None")
    print("Invalid procedural cloneOf references       :", invalid_clones or "None")
    print("Invalid decorative entries                  :", invalid_decorative or "None")
    print("Part-map IDs not in registry (non-decor)    :", map_not_in_registry or "None")
    print("Stray GLB scene meshes not in part-map      :", stray_glb_meshes or "None")
    print("Procedural/anchor parts (no mesh allowed)   :", procedural_parts or "None")
    print("Decorative parts (unmonitored)              :", decorative_parts or "None")

    has_error = bool(
        registry_not_in_map
        or missing_meshes_in_glb
        or invalid_clones
        or invalid_decorative
        or map_not_in_registry
        or stray_glb_meshes
    )
    return 1 if has_error else 0


if __name__ == "__main__":
    sys.exit(validate())
