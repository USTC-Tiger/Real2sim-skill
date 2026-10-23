"""Validate evidence bookkeeping, required gates and artifact hashes, not simulation."""
import argparse
import datetime
import json
import math
import re
from pathlib import Path
from _common import digest, project_file, read_json, write_json

GATES = ["input", "geometry", "visual", "physics", "runtime", "semantics", "task", "portability"]
LEVELS = {
    "geometry": ["input", "geometry"],
    "visual": ["input", "geometry", "visual"],
    "runtime": ["input", "geometry", "visual", "physics", "runtime", "portability"],
}
LEVELS["task"] = LEVELS["runtime"] + ["task"]


def positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def validate(root, level=None):
    root = Path(root).expanduser().resolve()
    errors, blockers = [], []
    report = {"project": str(root), "record_valid": False, "ready": False,
              "errors": errors, "blockers": blockers, "simulation_executed_by_this_tool": False}
    try:
        spec = read_json(root / "asset_spec.json")
        record = read_json(root / "validation.json")
        if not isinstance(spec, dict) or not isinstance(record, dict):
            raise ValueError("Specification and validation must be JSON objects")
        level = level or spec.get("requested_level")
        if level not in LEVELS:
            raise ValueError("Unknown requested level")
        report["level"] = level
        if spec.get("schema_version") != "1.0" or record.get("schema_version") != "1.0":
            errors.append("Unsupported schema_version")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", str(spec.get("asset_id", ""))):
            errors.append("Invalid asset_id")
        if spec.get("kind") not in {"rigid", "articulated", "deformable"}:
            errors.append("Invalid asset kind")
        if not isinstance(spec.get("revision"), str) or not spec["revision"].strip():
            errors.append("Missing revision")
        for axis in ["width", "depth", "height"]:
            value = spec.get("dimensions_m", {}).get(axis)
            limit = spec.get("dimension_limits_m", {}).get(axis + "_max")
            if value is None:
                blockers.append("Unknown nominal dimension: " + axis)
            elif not positive(value):
                errors.append("Dimension must be a finite positive number: " + axis)
            if limit is not None:
                if not positive(limit):
                    errors.append("Invalid dimension limit: " + axis)
                elif positive(value) and value > limit + 1e-12:
                    errors.append("Dimension exceeds user limit: " + axis)
        if not spec.get("dimension_evidence"):
            blockers.append("Missing dimension provenance")
        if spec.get("coordinate", {}).get("length_unit") != "m":
            errors.append("Normalize the project contract to metres before validation")
        references = spec.get("references")
        if not isinstance(references, list):
            errors.append("references must be a list")
        elif not references:
            blockers.append("No source photo references recorded")
        else:
            for reference in references:
                try:
                    path = project_file(root, reference["path"])
                    if reference.get("sha256") != digest(path):
                        errors.append("Reference hash mismatch: " + reference["path"])
                except (KeyError, TypeError, ValueError, OSError) as exc:
                    errors.append("Invalid reference: " + str(exc))
        required = list(LEVELS[level])
        if level in {"runtime", "task"}:
            target = spec.get("target", {})
            for key in ["adapter", "engine", "engine_version", "loader"]:
                value = target.get(key)
                if not isinstance(value, str) or not value.strip() or value.lower() in {"unknown", "unselected", "tbd"}:
                    blockers.append("Target not specified: " + key)
            if not spec.get("physics", {}).get("model"):
                blockers.append("Physical model not selected")
            if spec.get("semantics", {}).get("required") is True:
                required.append("semantics")
        if level == "task" and spec.get("task", {}).get("required") is not True:
            blockers.append("Task level requires task.required=true")
        needed_deliverables = ["source_entrypoints", "visual"]
        if level in {"runtime", "task"}:
            needed_deliverables.append("runtime")
        for key in needed_deliverables:
            entries = spec.get("deliverables", {}).get(key, [])
            if not isinstance(entries, list):
                errors.append("deliverables." + key + " must be a list")
            elif not entries:
                blockers.append("No declared deliverables: " + key)
            else:
                for entry in entries:
                    try:
                        project_file(root, entry)
                    except (ValueError, OSError) as exc:
                        errors.append("Invalid deliverable: " + str(exc))
        gates = record.get("gates", {})
        report["required_gates"] = required
        report["gate_statuses"] = {}
        for name in GATES:
            gate = gates.get(name)
            if not isinstance(gate, dict):
                errors.append("Missing or invalid gate: " + name)
                continue
            status = gate.get("status")
            report["gate_statuses"][name] = status
            if status not in {"pass", "fail", "pending", "not_applicable"}:
                errors.append("Invalid status: " + name)
            if name in required and status != "pass":
                blockers.append(name + ": " + str(status))
            if status == "not_applicable" and not str(gate.get("summary", "")).strip():
                errors.append("not_applicable needs a reason: " + name)
            if status != "pass":
                continue
            if not str(gate.get("summary", "")).strip():
                errors.append("Pass needs a summary: " + name)
            try:
                stamp = datetime.datetime.fromisoformat(str(gate.get("checked_utc")).replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    raise ValueError("Timestamp needs a timezone")
            except ValueError:
                errors.append("Pass needs an ISO timestamp with timezone: " + name)
            evidence = gate.get("evidence")
            if not isinstance(evidence, list) or not evidence:
                errors.append("Pass needs evidence files: " + name)
            else:
                for entry in evidence:
                    try:
                        project_file(root, entry)
                    except (ValueError, OSError) as exc:
                        errors.append(name + " evidence: " + str(exc))
            hashes = gate.get("artifact_sha256")
            if not isinstance(hashes, dict) or "asset_spec.json" not in hashes:
                errors.append("Pass must hash asset_spec.json and tested artifacts: " + name)
                continue
            groups = {"geometry": ["source_entrypoints", "visual"], "visual": ["visual"], "runtime": ["runtime"]}.get(name, [])
            for group in groups:
                for relative in spec.get("deliverables", {}).get(group, []):
                    if relative not in hashes:
                        errors.append(name + " must hash declared deliverable: " + relative)
            for relative, expected in hashes.items():
                try:
                    if relative == "validation.json":
                        raise ValueError("Do not hash validation.json recursively")
                    path = project_file(root, relative)
                    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
                        raise ValueError("Invalid SHA-256 for " + relative)
                    if digest(path) != expected.lower():
                        errors.append(name + " stale artifact: " + relative)
                except (ValueError, OSError) as exc:
                    errors.append(name + " hash: " + str(exc))
        report["record_valid"] = not errors
        report["ready"] = not errors and not blockers
    except (ValueError, TypeError, AttributeError, OSError) as exc:
        errors.append(str(exc))
    return report


def exit_code(report):
    return 1 if report["errors"] else 0 if report["ready"] else 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("--level", choices=list(LEVELS))
    p.add_argument("--output", type=Path)
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    report = validate(args.project, args.level)
    if args.output:
        write_json(args.output, report, args.overwrite)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(exit_code(report))


if __name__ == "__main__":
    main()
