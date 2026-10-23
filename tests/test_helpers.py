"""Isolated behavioral checks for project integrity and evidence handling."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
from _common import digest, read_json, write_json
from init_project import create_project
from package_project import package
from validate_project import validate, exit_code


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="photo-asset-skill-test-")
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.photo = self.base / "input.jpg"
        self.photo.write_bytes(b"Test fixture, not a real source photo")
        self.project = create_project(self.base / "item", "test-item", "rigid", [self.photo])

    def complete_record_fixture(self):
        spec = read_json(self.project / "asset_spec.json")
        spec["dimensions_m"] = {"width": .08, "depth": .04, "height": .12}
        spec["dimension_evidence"] = [{"source": "test_fixture", "basis": "Synthetic specification"}]
        spec["target"] = {"adapter": "test", "engine": "synthetic", "engine_version": "1", "loader": "test"}
        spec["deliverables"] = {"source_entrypoints": ["source/build.py"],
                                "visual": ["models/visual.bin"], "runtime": ["models/runtime.bin"]}
        for relative in ["source/build.py", "models/visual.bin", "models/runtime.bin", "reports/evidence.json"]:
            (self.project / relative).write_text("synthetic test data", encoding="utf-8")
        write_json(self.project / "asset_spec.json", spec, True)
        record = read_json(self.project / "validation.json")
        for gate in record["gates"].values():
            gate.update(status="pass", summary="Synthetic record-checker fixture; no simulation claim",
                        checked_utc="2026-01-01T00:00:00Z", evidence=["reports/evidence.json"],
                        artifact_sha256={"asset_spec.json": digest(self.project / "asset_spec.json"),
                                         "source/build.py": digest(self.project / "source/build.py"),
                                         "models/visual.bin": digest(self.project / "models/visual.bin"),
                                         "models/runtime.bin": digest(self.project / "models/runtime.bin")})
        write_json(self.project / "validation.json", record, True)
        return spec, record

    def test_initialization_copies_inputs_and_refuses_overwrite(self):
        spec = read_json(self.project / "asset_spec.json")
        self.assertEqual(spec["references"][0]["sha256"], digest(self.photo))
        before = digest(self.project / "asset_spec.json")
        with self.assertRaises(FileExistsError):
            create_project(self.project, "other-id", "rigid")
        self.assertEqual(before, digest(self.project / "asset_spec.json"))

    def test_new_project_cannot_be_ready(self):
        report = validate(self.project)
        self.assertTrue(report["record_valid"])
        self.assertFalse(report["ready"])
        self.assertEqual(exit_code(report), 2)

    def test_required_failure_wins_over_global_passed_flag(self):
        _, record = self.complete_record_fixture()
        self.assertTrue(validate(self.project)["ready"])
        record["passed"] = True
        record["gates"]["physics"]["status"] = "fail"
        write_json(self.project / "validation.json", record, True)
        report = validate(self.project)
        self.assertFalse(report["ready"])
        self.assertIn("physics: fail", report["blockers"])

    def test_changed_artifact_invalidates_pass_evidence(self):
        self.complete_record_fixture()
        (self.project / "models/runtime.bin").write_bytes(b"new geometry")
        report = validate(self.project)
        self.assertFalse(report["record_valid"])
        self.assertTrue(any("stale artifact" in error for error in report["errors"]))

    def test_pass_cannot_omit_the_declared_runtime_file_hash(self):
        _, record = self.complete_record_fixture()
        del record["gates"]["runtime"]["artifact_sha256"]["models/runtime.bin"]
        write_json(self.project / "validation.json", record, True)
        self.assertTrue(any("must hash declared deliverable" in error for error in validate(self.project)["errors"]))

    def test_evidence_cannot_escape_project(self):
        _, record = self.complete_record_fixture()
        record["gates"]["runtime"]["evidence"] = ["../input.jpg"]
        write_json(self.project / "validation.json", record, True)
        self.assertFalse(validate(self.project)["record_valid"])

    def test_user_size_limit_is_enforced(self):
        spec = read_json(self.project / "asset_spec.json")
        spec["dimensions_m"]["width"] = .2
        spec["dimension_limits_m"]["width_max"] = .1
        write_json(self.project / "asset_spec.json", spec, True)
        self.assertTrue(any("exceeds user limit" in e for e in validate(self.project)["errors"]))

    def test_not_applicable_cannot_bypass_required_semantics(self):
        spec, record = self.complete_record_fixture()
        spec["semantics"]["required"] = True
        write_json(self.project / "asset_spec.json", spec, True)
        for gate in record["gates"].values():
            gate["artifact_sha256"]["asset_spec.json"] = digest(self.project / "asset_spec.json")
        record["gates"]["semantics"].update(status="not_applicable", summary="Attempted bypass")
        write_json(self.project / "validation.json", record, True)
        self.assertIn("semantics: not_applicable", validate(self.project)["blockers"])

    def test_archive_hashes_match_actual_payload_and_do_not_change_state(self):
        before = digest(self.project / "validation.json")
        output = self.base / "item.zip"
        manifest = package(self.project, output)
        self.assertEqual(before, digest(self.project / "validation.json"))
        with zipfile.ZipFile(output) as archive:
            saved = json.loads(archive.read("item/MANIFEST.sha256.json"))
            self.assertEqual(len(manifest["files"]), len(saved["files"]))
            for row in saved["files"]:
                data = archive.read("item/" + row["path"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])
                self.assertEqual(len(data), row["bytes"])
        with self.assertRaises(FileExistsError):
            package(self.project, output)
        with self.assertRaises(ValueError):
            package(self.project, self.project / "recursive.zip")


class VisualAndGeometryTests(unittest.TestCase):
    def test_comparison_keeps_both_aspect_ratios_and_equal_height(self):
        try:
            from PIL import Image
            from compare_views import compare
        except ImportError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="photo-asset-image-test-") as folder:
            root = Path(folder)
            Image.new("RGB", (100, 200), "red").save(root / "ref.png")
            Image.new("RGB", (300, 100), "blue").save(root / "render.png")
            write_json(root / "pairs.json", {"pairs": [{"label": "Front", "reference": "ref.png", "render": "render.png"}]})
            report = compare(root / "pairs.json", root / "comparison.png")
            a, b = report["pairs"][0]["sources"]
            self.assertEqual(a["display_size"][1], b["display_size"][1])
            for row in [a, b]:
                width, height = row["display_size"]
                sw, sh = row["cropped_size"]
                self.assertLessEqual(abs(width - sw * height / sh), .5)

    def test_mesh_inspection_honors_scene_graph_transforms(self):
        try:
            import numpy as np
            import trimesh
            from inspect_mesh import inspect
        except ImportError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="photo-asset-mesh-test-") as folder:
            root = Path(folder)
            box = trimesh.creation.box(extents=[.02, .03, .04])
            transform = trimesh.transformations.rotation_matrix(np.pi/2, [0, 0, 1])
            transform[:3, 3] = [.1, .2, .3]
            scene = trimesh.Scene()
            scene.add_geometry(box, transform=transform)
            path = root / "transformed.glb"
            path.write_bytes(scene.export(file_type="glb"))
            report = inspect(path, "Z", [.03, .02, .04], 1e-6, True)
            self.assertTrue(report["passed"], report)
            np.testing.assert_allclose(np.mean(report["bounds_xyz_m"], axis=0), [.1, .2, .3], atol=1e-6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
