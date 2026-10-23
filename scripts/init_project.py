"""Create a new photo-to-asset project; never overwrite an existing directory."""
import argparse
import json
import re
import shutil
from pathlib import Path
from _common import digest, read_json, write_json


def create_project(output, asset_id, kind, references=(), level="runtime"):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", asset_id):
        raise ValueError("asset-id must contain 1-64 lower-case letters, digits or hyphens")
    if kind not in {"rigid", "articulated", "deformable"}:
        raise ValueError("Unsupported kind")
    if level not in {"geometry", "visual", "runtime", "task"}:
        raise ValueError("Unsupported level")
    refs = [Path(path).expanduser().resolve() for path in references]
    for path in refs:
        if not path.is_file():
            raise FileNotFoundError(path)
    output = Path(output).expanduser().absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError("Output already exists: " + str(output))
    templates = Path(__file__).resolve().parent.parent / "assets"
    spec = read_json(templates / "asset_spec.template.json")
    validation = read_json(templates / "validation.template.json")
    output.mkdir(parents=True, exist_ok=False)
    for folder in ["reference", "source", "models", "meshes", "textures", "renders", "reports"]:
        (output / folder).mkdir()
    spec.update(asset_id=asset_id, kind=kind, requested_level=level)
    spec["physics"]["model"] = {"rigid": "rigid", "articulated": "articulated_rigid", "deformable": None}[kind]
    spec["task"]["required"] = level == "task"
    for index, path in enumerate(refs):
        safe = re.sub(r"[^\w.\-]", "_", path.name)
        relative = Path("reference") / f"{index:03d}_{safe}"
        shutil.copy2(path, output / relative)
        spec["references"].append({"path": relative.as_posix(), "view": "unknown", "sha256": digest(output / relative)})
    write_json(output / "asset_spec.json", spec)
    write_json(output / "validation.json", validation)
    write_json(output / "parameters.json", {"schema_version": "1.0", "units": "m", "values": {}, "sources": {}})
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--asset-id", required=True)
    p.add_argument("--kind", required=True, choices=["rigid", "articulated", "deformable"])
    p.add_argument("--reference", action="append", default=[], type=Path)
    p.add_argument("--level", default="runtime", choices=["geometry", "visual", "runtime", "task"])
    args = p.parse_args()
    root = create_project(args.output, args.asset_id, args.kind, args.reference, args.level)
    print(json.dumps({"project": str(root), "geometry_created": False, "ready": False}))


if __name__ == "__main__":
    main()
