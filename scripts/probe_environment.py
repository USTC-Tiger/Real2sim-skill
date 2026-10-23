"""Record package metadata and GPU identity without starting a simulator."""
import argparse
import datetime
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from _common import write_json


def probe():
    names = ["numpy", "scipy", "trimesh", "scikit-image", "manifold3d", "Pillow", "torch",
             "omnigibson", "isaacsim", "mujoco", "usd-core", "imageio", "imageio-ffmpeg"]
    packages = {}
    for name in names:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    gpu = {"available": False}
    command = shutil.which("nvidia-smi")
    if command:
        try:
            result = subprocess.run([command, "--query-gpu=name,driver_version", "--format=csv,noheader"],
                                    capture_output=True, text=True, timeout=15, check=False)
            gpu = {"available": result.returncode == 0, "output": result.stdout.strip(),
                   "error": result.stderr.strip(), "returncode": result.returncode}
        except (OSError, subprocess.TimeoutExpired) as exc:
            gpu["error"] = str(exc)
    return {"checked_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
            "packages": packages, "gpu": gpu, "engine_launch_tested": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    result = probe()
    if args.output:
        write_json(args.output, result, args.overwrite)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
