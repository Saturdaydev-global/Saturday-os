import unittest
from extension_policy import plan, validate


class ExtensionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.ref = {"sat_ext_reference": {"version": "1.0.0", "min_core": "0.1.0",
                                         "max_core_exclusive": "0.2.0"}}

    def test_native_install_and_upgrade_plan(self):
        self.assertEqual(plan({}, self.ref, "0.1.0"), (["sat_ext_reference"], []))
        self.assertEqual(plan(self.ref, self.ref, "0.1.1"), ([], []))
        next_ref = {"sat_ext_reference": dict(self.ref["sat_ext_reference"], version="1.1.0")}
        self.assertEqual(plan(self.ref, next_ref, "0.1.1"), ([], ["sat_ext_reference"]))
        for old, new, core in ((self.ref, {}, "0.1.1"), (next_ref, self.ref, "0.1.1"),
                               (self.ref, self.ref, "0.2.0"),
                               (self.ref, {"sat_ext_reference": dict(self.ref["sat_ext_reference"],
                                max_core_exclusive="0.3.0")}, "0.1.1")):
            with self.assertRaises(ValueError):
                plan(old, new, core)

    def test_invalid_metadata(self):
        for catalog in ({"stock": self.ref["sat_ext_reference"]},
                        {"sat_ext_reference": {"version": "latest"}},
                        {"sat_ext_reference": dict(self.ref["sat_ext_reference"], version="1.01.0")}):
            with self.assertRaises(ValueError):
                validate(catalog, "0.1.0")


if __name__ == "__main__":
    unittest.main()
