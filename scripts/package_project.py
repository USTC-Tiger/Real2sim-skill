"""Package a project with hashes. Packaging never changes validation status."""
import argparse
import datetime
import hashlib
import json
import os
import zipfile
from pathlib import Path

EXCLUDED = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules"}


def package(root, output):
    root = Path(root).expanduser().resolve()
    output = Path(output).expanduser().absolute()
    if not root.is_dir():
        raise NotADirectoryError(root)
    if output.resolve().is_relative_to(root):
        raise ValueError("ZIP output must be outside the project")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    files = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED)
        for name in dirs + names:
            if (Path(current) / name).is_symlink():
                raise ValueError("Materialize symlinks before packaging: " + str(Path(current) / name))
        for name in sorted(names):
            if name == ".env" or name.startswith(".env."):
                continue
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            if relative == "MANIFEST.sha256.json":
                raise ValueError("MANIFEST.sha256.json is reserved for the archive manifest")
            files.append((path, relative))
    if not files:
        raise ValueError("Project is empty")
    manifest = {"schema_version": "1.0", "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "files": [],
                "validation_status_changed": False}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, relative in files:
                before = path.stat()
                hasher = hashlib.sha256()
                size = 0
                with path.open("rb") as source, archive.open(root.name + "/" + relative, "w") as dest:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        hasher.update(block)
                        size += len(block)
                        dest.write(block)
                after = path.stat()
                if before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size:
                    raise RuntimeError("Project changed while packaging: " + relative)
                manifest["files"].append({"path": relative, "bytes": size, "sha256": hasher.hexdigest()})
            archive.writestr(root.name + "/MANIFEST.sha256.json", json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    result = package(args.project, args.output)
    print(json.dumps({"archive": str(args.output), "files": len(result["files"]), "validation_status_changed": False}))


if __name__ == "__main__":
    main()
