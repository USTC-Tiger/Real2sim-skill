"""Shared, dependency-free project utilities."""
import hashlib
import json
from pathlib import Path, PureWindowsPath


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data, overwrite=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w" if overwrite else "x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def project_file(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("Expected a non-empty project-relative file path")
    relative = Path(value)
    windows = PureWindowsPath(value)
    if relative.is_absolute() or windows.drive or ".." in relative.parts or ".." in windows.parts:
        raise ValueError("Path must remain relative to the project: " + value)
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path escapes project, possibly through a symlink: " + value)
    if not path.is_file():
        raise FileNotFoundError(path)
    return path
