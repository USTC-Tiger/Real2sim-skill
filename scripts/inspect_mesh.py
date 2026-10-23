"""Inspect transformed triangle meshes; this does not run collision or physics tests."""
import argparse
import json
from pathlib import Path
import numpy as np
import trimesh
from _common import digest, write_json


def inspect(path, up_axis="Z", expected_size=None, tolerance_m=0.0001, require_volume=False):
    path = Path(path).resolve()
    scene = trimesh.load(str(path), force="scene", process=False)
    pieces = []
    errors = []
    all_vertices = []
    for node in sorted(scene.graph.nodes_geometry):
        transform, geometry_name = scene.graph[node]
        original = scene.geometry[geometry_name]
        if not isinstance(original, trimesh.Trimesh):
            errors.append("Non-triangle geometry: " + str(node))
            continue
        mesh = original.copy()
        mesh.apply_transform(transform)
        vertices, faces = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        finite = bool(np.isfinite(vertices).all())
        if len(vertices) == 0 or len(faces) == 0:
            errors.append("Empty mesh: " + str(node))
        if not finite:
            errors.append("Non-finite vertices: " + str(node))
            continue
        if len(faces) and (faces.min() < 0 or faces.max() >= len(vertices)):
            errors.append("Invalid face indices: " + str(node))
            continue
        volume_ok = bool(mesh.is_volume)
        if require_volume and not volume_ok:
            errors.append("Expected closed, consistently oriented volume: " + str(node))
        degenerates = int(np.count_nonzero(mesh.area_faces <= 1e-18))
        if degenerates:
            errors.append("Degenerate triangles in " + str(node) + ": " + str(degenerates))
        pieces.append({"node": str(node), "vertices": len(vertices), "triangles": len(faces),
                       "watertight": bool(mesh.is_watertight), "winding_consistent": bool(mesh.is_winding_consistent),
                       "is_volume": volume_ok, "signed_volume_m3": float(mesh.volume),
                       "degenerate_triangles": degenerates})
        all_vertices.append(vertices)
    if not all_vertices:
        errors.append("No finite triangle geometry found")
        bounds = extent = ordered = None
    else:
        vertices = np.concatenate(all_vertices)
        bounds_array = np.stack([vertices.min(axis=0), vertices.max(axis=0)])
        extents = bounds_array[1] - bounds_array[0]
        bounds, extent = bounds_array.tolist(), extents.tolist()
        ordered = extents[[0, 1, 2] if up_axis == "Z" else [0, 2, 1]].tolist()
        if expected_size is not None:
            expected = np.asarray(expected_size, dtype=float)
            if expected.shape != (3,) or not np.isfinite(expected).all() or (expected <= 0).any():
                raise ValueError("expected-size must be positive W D H in metres")
            if not np.allclose(ordered, expected, rtol=0, atol=tolerance_m):
                errors.append("World-transformed dimensions differ from requested W D H")
    return {"passed": not errors, "source_name": path.name, "source_sha256": digest(path),
            "assumed_length_unit": "m", "assumed_up_axis": up_axis,
            "scene_graph_transforms_applied": True, "bounds_xyz_m": bounds,
            "extents_xyz_m": extent, "dimensions_wdh_m": ordered, "pieces": pieces,
            "expected_dimensions_wdh_m": expected_size, "dimension_tolerance_m": tolerance_m,
            "volume_required_per_piece": require_volume, "errors": errors,
            "collision_or_simulation_validated": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mesh", type=Path)
    p.add_argument("--up-axis", choices=["Y", "Z"], default="Z")
    p.add_argument("--expected-size", nargs=3, type=float, metavar=("WIDTH", "DEPTH", "HEIGHT"))
    p.add_argument("--tolerance-m", type=float, default=0.0001)
    p.add_argument("--require-volume", action="store_true")
    p.add_argument("--output", type=Path)
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    if args.tolerance_m < 0 or not np.isfinite(args.tolerance_m):
        p.error("tolerance-m must be finite and nonnegative")
    report = inspect(args.mesh, args.up_axis, args.expected_size, args.tolerance_m, args.require_volume)
    if args.output:
        write_json(args.output, report, args.overwrite)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
