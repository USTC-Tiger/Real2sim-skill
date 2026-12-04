"""Inspect standalone Isaac Sim asset stages. Requires an OpenUSD Python environment."""
import argparse
import json
from pathlib import Path

from importlib.util import find_spec


def inspect(path, require_rigid):
    from pxr import Usd, UsdGeom, UsdPhysics, UsdUtils

    file = Path(path).resolve(strict=True)
    stage = Usd.Stage.Open(str(file))
    if not stage:
        raise ValueError(f"could not open {file.name}")
    root = stage.GetDefaultPrim()
    if not root:
        raise ValueError(f"{file.name} lacks a default prim")
    _, assets, unresolved = UsdUtils.ComputeAllDependencies(str(file))
    if unresolved:
        raise ValueError(f"{file.name} unresolved dependencies: {list(unresolved)}")
    prims = list(Usd.PrimRange(root))
    colliders = [str(p.GetPath()) for p in prims if p.HasAPI(UsdPhysics.CollisionAPI)]
    bodies = [str(p.GetPath()) for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    if require_rigid and (not bodies or not colliders):
        raise ValueError(f"{file.name} needs both a rigid body and collision geometry")
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"], False)
    extent = cache.ComputeWorldBound(root).ComputeAlignedRange()
    if extent.IsEmpty():
        raise ValueError(f"{file.name} has no visual extent")
    scale = UsdGeom.GetStageMetersPerUnit(stage)
    return dict(file=file.name, default_prim=str(root.GetPath()), up_axis=str(UsdGeom.GetStageUpAxis(stage)),
                meters_per_unit=scale, visual_size_m=[float(v)*scale for v in extent.GetSize()],
                rigid_bodies=bodies, colliders=colliders, resolved_external_assets=len(assets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", nargs="+")
    parser.add_argument("--require-rigid", action="store_true")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    app = None
    if find_spec("pxr") is None:
        if find_spec("isaacsim") is None:
            parser.error("run with OpenUSD (pxr) or the Isaac Sim Python interpreter")
        from isaacsim import SimulationApp

        app = SimulationApp({"headless": True})
    try:
        rows = [inspect(p, args.require_rigid) for p in args.assets]
        result = json.dumps(rows, indent=2, ensure_ascii=False)
        if args.json:
            args.json.write_text(result + "\n", encoding="utf-8")
        print(result, flush=True)
    finally:
        if app is not None:
            app.close()


if __name__ == "__main__":
    main()
