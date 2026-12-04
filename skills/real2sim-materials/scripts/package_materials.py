"""Archive a staged reconstruction handoff and add a tree of the actual files."""
import argparse
import os
import zipfile
from pathlib import Path


def file_tree(paths, prefix=""):
    groups = {}
    for path in sorted(paths, key=lambda parts: tuple(p.casefold() for p in parts)):
        groups.setdefault(path[0], [])
        if len(path) > 1:
            groups[path[0]].append(path[1:])
    for i, (name, children) in enumerate(groups.items()):
        last = i == len(groups) - 1
        yield prefix + ("└─ " if last else "├─ ") + name + ("/" if children else "")
        if children:
            yield from file_tree(children, prefix + ("   " if last else "│  "))


def pack(root, output):
    root = root.resolve(strict=True)
    output = output.resolve()
    if not root.is_dir() or output.suffix.lower() != ".zip" or root in output.parents:
        raise ValueError("supply a source directory and a new ZIP outside that directory")
    files = []
    for directory, folders, names in os.walk(root):
        base = Path(directory)
        folders[:] = [s for s in folders if not s.startswith(".") and s != "__pycache__"]
        for name in folders + names:
            if not name.startswith(".") and (base / name).is_symlink():
                raise ValueError(f"stage a regular file or directory instead of a link: {name}")
        files.extend(base / name for name in names if not name.startswith(".") and name != "Thumbs.db")
    index = "文件目录.txt"
    if not files or any(p.parent == root and p.name.casefold() == index.casefold() for p in files):
        raise ValueError("stage the deliverables and reserve 文件目录.txt for the generated tree")
    tree = [root.name + "/", *file_tree([p.relative_to(root).parts for p in files] + [(index,)])]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        try:
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
                for path in sorted(files):
                    archive.write(path, (Path(root.name) / path.relative_to(root)).as_posix())
                archive.writestr(f"{root.name}/{index}", ("\n".join(tree) + "\n").encode("utf-8"))
            stream.flush()
            with zipfile.ZipFile(output) as archive:
                failed = archive.testzip()
                if failed:
                    raise ValueError(f"ZIP verification failed for {failed}")
        except BaseException:
            stream.close()
            output.unlink()
            raise
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        count = pack(args.root, args.output)
        print(f"{args.output}: {count} staged files and a generated directory listing")
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")
