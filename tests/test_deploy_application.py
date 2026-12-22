import unittest

from scripts.deploy_application import dry_run_enabled


class DryRunModeTests(unittest.TestCase):
    def test_false_is_boolean_false(self):
        self.assertIs(dry_run_enabled("false"), False)

    def test_true_is_boolean_true(self):
        self.assertIs(dry_run_enabled("true"), True)

    def test_invalid_mode_is_rejected(self):
        with self.assertRaises(SystemExit):
            dry_run_enabled("yes")


if __name__ == "__main__":
    unittest.main()
