"""uv run python -m unittest discover -s tools/precommit"""
import unittest

import check_files


class Refused(unittest.TestCase):
    def test_allowed(self):
        self.assertEqual(check_files.refused(
            ["a.py", "docs/b.md", "ruff.toml", ".pre-commit-config.yaml", "x/.gitignore",
             ".github/CODEOWNERS", "power/river_ble/LICENSE-APACHE", "src/lib.rs", "x/Cargo.lock",
             "power/guard/farmverse-plug-guard", "a.service", "a.timer", "a.sh"]), [])

    def test_refused(self):
        paths = ["power/river_ble/device/ble_secrets.json", "keydata.bin", "ecoflow_user_id",
                 "river_config.json", "a.env", "key.pem", "unknown", "other.lock", "target/debug/app.bin"]
        self.assertEqual(check_files.refused(paths), paths)

    def test_exit_code(self):
        self.assertEqual(check_files.main(["a.py"]), 0)
        self.assertEqual(check_files.main(["a.bin"]), 1)


if __name__ == "__main__":
    unittest.main()
