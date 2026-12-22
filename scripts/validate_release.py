#!/usr/bin/env python3
"""Validate release metadata against the platform-owned application registry."""

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = REPO_ROOT / "registry" / "applications.yaml"
SOURCE_SHA_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}\Z")


class ValidationError(Exception):
    """A release request does not match the registered application binding."""


def load_applications(registry_path):
    with registry_path.open(encoding="utf-8") as stream:
        registry = yaml.safe_load(stream)
    if not isinstance(registry, dict) or not isinstance(registry.get("applications"), dict):
        raise ValidationError("registry must contain an applications mapping")
    return registry["applications"]


def required_string(entry, field, application):
    value = entry.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"registry entry {application!r} has no valid {field}")
    return value


def validate_release(args):
    applications = load_applications(args.registry)
    application = args.application
    if application not in applications:
        raise ValidationError(f"unregistered application: {application}")
    entry = applications[application]
    if not isinstance(entry, dict):
        raise ValidationError(f"registry entry {application!r} must be a mapping")

    source_repository = required_string(entry, "source_repository", application)
    source_ref = required_string(entry, "source_ref", application)
    image_repository = required_string(entry, "image_repository", application)
    configuration_path = required_string(entry, "configuration_path", application)

    if args.source_repository != source_repository:
        raise ValidationError("source repository does not match the registered binding")
    if args.source_ref != source_ref:
        raise ValidationError("source ref does not match the registered binding")
    if not SOURCE_SHA_PATTERN.fullmatch(args.source_sha):
        raise ValidationError("source_sha must be a lowercase Git SHA-1 or SHA-256")

    image_prefix = f"{image_repository}@sha256:"
    if not args.image.startswith(image_prefix):
        raise ValidationError("image must use the registered repository and a sha256 digest")
    if not DIGEST_PATTERN.fullmatch(args.image[len(image_prefix):]):
        raise ValidationError("image digest must be 64 lowercase hexadecimal characters")

    kubernetes = entry.get("kubernetes")
    if not isinstance(kubernetes, dict):
        raise ValidationError(f"registry entry {application!r} has no kubernetes identity")
    for field in ("namespace", "deployment", "service"):
        required_string(kubernetes, field, application)
    expected_html = required_string(entry, "expected_html", application)

    for field in ("hostnames", "assets", "routes"):
        values = entry.get(field)
        if not isinstance(values, list) or not values or not all(
            isinstance(value, str) and value for value in values
        ):
            raise ValidationError(f"registry entry {application!r} has no valid {field}")

    repo_root = REPO_ROOT.resolve()
    resolved_configuration = (repo_root / configuration_path).resolve()
    try:
        resolved_configuration.relative_to(repo_root)
    except ValueError as error:
        raise ValidationError("configuration path must stay inside the platform repository") from error
    if not resolved_configuration.is_dir():
        raise ValidationError(f"configuration path does not exist: {configuration_path}")
    for route in entry["routes"]:
        route_path = (resolved_configuration / route).resolve()
        try:
            route_path.relative_to(resolved_configuration)
        except ValueError as error:
            raise ValidationError("route paths must stay inside the application configuration directory") from error
        if not route_path.is_file():
            raise ValidationError(f"registered route does not exist: {route}")

    return {
        "application": application,
        "source_repository": args.source_repository,
        "source_ref": args.source_ref,
        "source_sha": args.source_sha,
        "image": args.image,
        "configuration_path": configuration_path,
        "namespace": kubernetes["namespace"],
        "deployment": kubernetes["deployment"],
        "service": kubernetes["service"],
        "expected_html": expected_html,
        "routes": entry["routes"],
        "hostnames": entry["hostnames"],
        "assets": entry["assets"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--application", required=True)
    parser.add_argument("--source-repository", required=True)
    parser.add_argument("--source-ref", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    try:
        result = validate_release(args)
    except (ValidationError, OSError, yaml.YAMLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
