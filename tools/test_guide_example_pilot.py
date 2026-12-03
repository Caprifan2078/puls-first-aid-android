"""Regression tests for the exact debug-only manifest contract."""
import copy
import unittest

from package_guide_example_pilot import coverage_summary, validate_pilot_manifest, pins_from, HTML, jpeg_geometry, pin_geometry


class PilotManifestTest(unittest.TestCase):
    def setUp(self):
        self.pins, self.topics = pins_from(HTML)
        self.rows = []
        for file, pins in self.pins.items():
            row = {**pins[0], "file": file, "bytes": 100,
                   "publication": "debug-review-only", "clinical_approval": False,
                   "visual_review": "pending", "rights_review": "pending",
                   "labels": [{"id": "guide:"+p, "group": "guide", "ru": self.topics[p]["ru"], "en": self.topics[p]["en"]}
                              for p in sorted({x["topic"] for x in pins})]}
            self.rows.append(row)
        self.payload = {"schema": 1, "review_only": self.rows,
                        "summary": {"photos": sum(f.endswith(".jpg") for f in self.pins),
                                    "videos": sum(f.endswith(".mp4") for f in self.pins),
                                    "bytes": 100*len(self.rows), "approved": 0,
                                    "step_examples": sum(map(len, self.pins.values())),
                                    "coverage": coverage_summary(self.pins, self.topics)}}

    def check(self, payload):
        return validate_pilot_manifest(payload, self.pins, self.topics)

    def test_jpeg_geometry_and_malformed_segments(self):
        def frame(w, h, marker=0xc0):
            return b"\xff\xd8\xff" + bytes([marker]) + b"\x00\x0b\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x01\x01\x11\x00\xff\xd9"
        self.assertEqual(jpeg_geometry(frame(1280, 852)), (1280, 852))
        self.assertEqual(jpeg_geometry(frame(420, 1280, 0xc2)), (420, 1280))
        for data in (b"", b"\xff\xd8\xff\xd9", frame(0, 10), frame(4097, 1),
                     frame(4000, 4000), frame(10, 10)[:8], b"\xff\xd8\xff\xe0\x00\x01"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                jpeg_geometry(data)

    def test_pinned_geometry_types_and_limits(self):
        self.assertIsNone(pin_geometry({"file": "example.mp4"}))
        for geometry in ({}, {"width": True, "height": 10}, {"width": 1.5, "height": 20},
                         {"width": 4000, "height": 4000}, {"width": -1, "height": 2}):
            with self.subTest(geometry=geometry), self.assertRaises(ValueError):
                pin_geometry({"file": "example.jpg", **geometry})
        with self.assertRaises(ValueError):
            pin_geometry({"file": "example.mp4", "width": 1})

    def test_exact_current_manifest(self):
        self.assertEqual(self.check(self.payload)["coverage"]["total_steps"], 504)
        self.assertEqual(self.check(self.payload)["coverage"]["approved_pilot_steps"], 0)

    def test_unique_step_not_association(self):
        pins = copy.deepcopy(self.pins)
        first = next(iter(pins))
        pins[first].append(copy.deepcopy(pins[first][0]))
        self.assertEqual(coverage_summary(pins, self.topics), coverage_summary(self.pins, self.topics))

    def test_bad_rows(self):
        mutations = (
            ("clinical_approval", True), ("visual_review", "approved"), ("rights_review", "approved"),
            ("publication", "release"), ("sha256", "0"*64), ("author", "wrong"),
            ("labels", []), ("bytes", True), ("bytes", 0), ("file", "../bad.jpg"),
        )
        for field, value in mutations:
            with self.subTest(field=field, value=value):
                bad = copy.deepcopy(self.payload)
                bad["review_only"][0][field] = value
                with self.assertRaises(ValueError):
                    self.check(bad)

    def test_duplicate_row_and_summary(self):
        bad = copy.deepcopy(self.payload)
        bad["review_only"][-1] = bad["review_only"][0]
        with self.assertRaises(ValueError):
            self.check(bad)
        for field, value in (("approved", 1), ("bytes", 99), ("step_examples", 999)):
            bad = copy.deepcopy(self.payload)
            bad["summary"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check(bad)
        bad = copy.deepcopy(self.payload)
        bad["summary"]["coverage"]["steps_with_examples"] += 1
        with self.assertRaises(ValueError):
            self.check(bad)


if __name__ == "__main__":
    unittest.main()
