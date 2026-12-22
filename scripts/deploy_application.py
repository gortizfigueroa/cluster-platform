#!/usr/bin/env python3
"""Deploy one registry-validated application release and clean up temporary access."""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def dry_run_enabled(value):
    normalized = value.lower()
    if normalized not in ("true", "false"):
        raise SystemExit("DRY_RUN must be true or false")
    return normalized == "true"


def kubectl(env, *args, **kwargs):
    return subprocess.run(["kubectl", *args], env=env, **kwargs)


def wait_for_kubernetes(env):
    for _ in range(24):
        result = kubectl(
            env,
            "get",
            "--raw=/version",
            "--request-timeout=5s",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode == 0:
            break
        time.sleep(5)
    else:
        raise RuntimeError("Kubernetes API did not become reachable")
    kubectl(
        env,
        "get",
        "--raw=/version",
        "--request-timeout=10s",
        stdout=subprocess.DEVNULL,
        check=True,
    )


def log_previous_image(release, env):
    result = kubectl(
        env,
        "-n",
        release["namespace"],
        "get",
        "deployment",
        release["deployment"],
        "-o",
        "jsonpath={.spec.template.spec.containers[0].image}",
        capture_output=True,
        text=True,
    )
    if result.returncode == 0 and result.stdout.strip():
        print(f"Previous image: {result.stdout.strip()}")


def apply(path, env, dry_run=False):
    args = ["apply"]
    if dry_run:
        args.append("--dry-run=server")
    args.extend(["-f", str(path)])
    kubectl(env, *args, check=True)


def render_deployment(configuration, image, workdir):
    source = configuration / "deployment.yaml"
    rendered = workdir / "deployment.yaml"
    text = source.read_text(encoding="utf-8")
    rendered_text, replacements = re.subn(
        r"(?m)^([ \t]*image:[ \t]*).*$",
        lambda match: match.group(1) + image,
        text,
        count=1,
    )
    if replacements != 1:
        raise RuntimeError("deployment manifest must contain exactly one image field")
    rendered.write_text(rendered_text, encoding="utf-8")
    return rendered


def verify_private(release, env, workdir):
    port = free_port()
    log_path = workdir / "port-forward.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                "kubectl",
                "-n",
                release["namespace"],
                "port-forward",
                "--address",
                "127.0.0.1",
                f"svc/{release['service']}",
                f"{port}:80",
            ],
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    try:
        verified = False
        for _ in range(30):
            result = subprocess.run(
                ["curl", "-fsS", f"http://127.0.0.1:{port}/"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if result.returncode == 0:
                verified = True
                break
            if process.poll() is not None:
                break
            time.sleep(1)
        if not verified:
            if log_path.exists():
                print(log_path.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
            raise RuntimeError("deployment did not respond through localhost port-forward")
        print("Deployment returned HTTP 200 through localhost port-forward")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def verify_public(release):
    for hostname in release["hostnames"]:
        verified = False
        for _ in range(30):
            root = subprocess.run(
                ["curl", "-fsS", f"https://{hostname}/"],
                capture_output=True,
                text=True,
            )
            if root.returncode == 0 and release["expected_html"] in root.stdout:
                assets_ok = True
                for asset in release["assets"]:
                    url = f"https://{hostname}{asset}"
                    result = subprocess.run(
                        ["curl", "-fsS", "-o", "/dev/null", url],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    if result.returncode != 0:
                        assets_ok = False
                        break
                if assets_ok:
                    verified = True
                    break
            time.sleep(2)
        if not verified:
            raise RuntimeError(f"deployment did not pass public checks through {hostname}")
        print(f"Deployment passed trusted HTTPS, HTML, and asset checks through {hostname}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release_json", type=Path)
    args = parser.parse_args()
    release = json.loads(args.release_json.read_text(encoding="utf-8"))
    required = {
        "image",
        "configuration_path",
        "namespace",
        "deployment",
        "service",
        "expected_html",
        "routes",
        "hostnames",
        "assets",
    }
    missing = sorted(required - release.keys())
    if missing:
        raise SystemExit(f"validated release is missing fields: {', '.join(missing)}")

    os.umask(0o077)
    env = os.environ.copy()
    dry_run = dry_run_enabled(env.get("DRY_RUN", "false"))
    temp_root = env.get("RUNNER_TEMP") or None
    workdir = Path(tempfile.mkdtemp(prefix="platform-deploy-", dir=temp_root))
    runner_ip = None
    fetched_dir = None
    failed = False

    def cleanup_failed(message):
        nonlocal failed
        print(f"Cleanup failed: {message}", file=sys.stderr)
        failed = True

    try:
        configuration = (REPO_ROOT / release["configuration_path"]).resolve()
        try:
            configuration.relative_to(REPO_ROOT.resolve())
        except ValueError as error:
            raise RuntimeError("configuration path escapes the platform repository") from error

        if not env.get("KAAS_RUNNER_IP"):
            with urllib.request.urlopen("https://api.ipify.org", timeout=15) as response:
                runner_ip = response.read().decode().strip()
        else:
            runner_ip = env["KAAS_RUNNER_IP"]
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts/kaas-ip-filter.py"), "add", runner_ip],
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        print(f"Temporary runner filter added: {runner_ip}")

        fetched = subprocess.check_output(
            ["bash", str(REPO_ROOT / "scripts/fetch-kubeconfig.sh")],
            env=env,
            text=True,
        ).strip()
        if not fetched:
            raise RuntimeError("kubeconfig fetch returned no path")
        fetched_path = Path(fetched)
        fetched_dir = fetched_path.parent
        kubeconfig = workdir / "kubeconfig"
        shutil.move(str(fetched_path), str(kubeconfig))
        kubeconfig.chmod(0o600)
        shutil.rmtree(fetched_dir)
        fetched_dir = None
        env["KUBECONFIG"] = str(kubeconfig)

        wait_for_kubernetes(env)
        log_previous_image(release, env)

        apply(configuration / "namespace.yaml", env, dry_run=dry_run)
        apply(configuration / "service.yaml", env, dry_run=dry_run)
        apply(render_deployment(configuration, release["image"], workdir), env, dry_run=dry_run)
        if not dry_run:
            kubectl(
                env,
                "-n",
                release["namespace"],
                "rollout",
                "status",
                f"deployment/{release['deployment']}",
                "--timeout=180s",
                check=True,
            )
        for route in release["routes"]:
            route_path = (configuration / route).resolve()
            try:
                route_path.relative_to(configuration)
            except ValueError as error:
                raise RuntimeError("registered route escapes the application directory") from error
            apply(route_path, env, dry_run=dry_run)

        if dry_run:
            print("Server-side dry-run complete; no resources were applied")
        else:
            verify_private(release, env, workdir)
            verify_public(release)
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        failed = True
    finally:
        if runner_ip:
            try:
                result = subprocess.run(
                    [sys.executable, str(REPO_ROOT / "scripts/kaas-ip-filter.py"), "remove", runner_ip],
                    env=env,
                )
                if result.returncode != 0:
                    cleanup_failed(f"runner IP filter {runner_ip}")
            except Exception as error:
                cleanup_failed(f"runner IP filter {runner_ip}: {error}")
        if fetched_dir is not None and fetched_dir.exists():
            try:
                shutil.rmtree(fetched_dir)
            except OSError as error:
                cleanup_failed(f"fetched credential directory: {error}")
        try:
            shutil.rmtree(workdir)
        except OSError as error:
            cleanup_failed(f"temporary directory: {error}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
