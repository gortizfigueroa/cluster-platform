import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_release.py"
VALID_RELEASE = {
    "application": "portfolio",
    "source_repository": "gortizfigueroa/gortiz-portfolio",
    "source_ref": "refs/heads/main",
    "source_sha": "a" * 40,
    "image": f"ghcr.io/gortizfigueroa/gortiz-portfolio@sha256:{'1' * 64}",
}


def invoke(**overrides):
    release = {**VALID_RELEASE, **overrides}
    command = [sys.executable, str(VALIDATOR)]
    for name, value in release.items():
        command.extend([f"--{name.replace('_', '-')}", value])
    return subprocess.run(command, cwd=ROOT, text=True, capture_output=True)


class ReleaseValidationTests(unittest.TestCase):
    def assert_rejected(self, **overrides):
        result = invoke(**overrides)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("error:", result.stderr)

    def test_valid_registered_release(self):
        result = invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["application"], "portfolio")
        self.assertEqual(payload["image"], VALID_RELEASE["image"])

    def test_wrong_source_repository_is_rejected(self):
        self.assert_rejected(source_repository="gortizfigueroa/other-repository")

    def test_wrong_source_ref_is_rejected(self):
        self.assert_rejected(source_ref="refs/heads/feature")

    def test_wrong_image_repository_is_rejected(self):
        self.assert_rejected(
            image=f"ghcr.io/other/portfolio@sha256:{'1' * 64}"
        )

    def test_mutable_image_tag_is_rejected(self):
        self.assert_rejected(image="ghcr.io/gortizfigueroa/gortiz-portfolio:latest")

    def test_malformed_digests_are_rejected(self):
        repository = "ghcr.io/gortizfigueroa/gortiz-portfolio"
        for image in (
            f"{repository}@sha256:abc",
            f"{repository}@sha256:{'A' * 64}",
            f"{repository}@sha256:{'g' * 64}",
            f"{repository}@sha512:{'a' * 128}",
        ):
            with self.subTest(image=image):
                self.assert_rejected(image=image)

    def test_unregistered_application_is_rejected(self):
        self.assert_rejected(application="unregistered")

    def test_invalid_source_sha_is_rejected(self):
        self.assert_rejected(source_sha="not-a-git-sha")


if __name__ == "__main__":
    unittest.main()
