#!/usr/bin/env python3
"""Temporarily add or remove one runner IP in the Infomaniak KaaS allowlist."""

import ipaddress
import json
import os
import sys
import urllib.request

API_ROOT = "https://api.infomaniak.com/1/public_clouds"


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"error: required environment variable is unset: {name}")
    return value


def normalized(network):
    interface = ipaddress.ip_interface(network)
    return ipaddress.ip_network(f"{interface.ip}/{interface.max_prefixlen}")


def request(token, method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in ("add", "remove"):
        raise SystemExit(f"usage: {sys.argv[0]} <add|remove> [ip]")
    action = sys.argv[1]
    token = required_env("INFOMANIAK_TOKEN")
    cloud_id = required_env("INFOMANIAK_PUBLIC_CLOUD_ID")
    project_id = required_env("INFOMANIAK_PROJECT_ID")
    kaas_id = required_env("INFOMANIAK_KAAS_ID")
    endpoint = f"{API_ROOT}/{cloud_id}/projects/{project_id}/kaas/{kaas_id}/ip_filters"

    candidate = sys.argv[2] if len(sys.argv) == 3 else os.environ.get("KAAS_RUNNER_IP")
    if not candidate:
        if action != "add":
            raise SystemExit("error: remove requires an IP argument or KAAS_RUNNER_IP")
        with urllib.request.urlopen("https://api.ipify.org", timeout=15) as response:
            candidate = response.read().decode().strip()
    candidate_network = normalized(candidate)
    candidate_cidr = str(candidate_network)

    current = request(token, "GET", endpoint)["data"]
    networks = {normalized(item) for item in current}
    if action == "add":
        if candidate_network in networks:
            print(candidate_cidr)
            return
        updated = current + [candidate_cidr]
    else:
        if candidate_network not in networks:
            print(f"runner filter already absent: {candidate_cidr}")
            return
        updated = [item for item in current if normalized(item) != candidate_network]

    result = request(token, "PUT", endpoint, {"ip_filters": updated})
    if result.get("result") != "success" or result.get("data") is not True:
        raise SystemExit("error: Infomaniak rejected the IP filter update")
    verified = {normalized(item) for item in request(token, "GET", endpoint)["data"]}
    present = candidate_network in verified
    if (action == "add" and not present) or (action == "remove" and present):
        raise SystemExit(f"error: could not verify {action} for {candidate_cidr}")

    if action == "add":
        print(candidate_cidr)
    else:
        print(f"runner filter removed: {candidate_cidr}")


if __name__ == "__main__":
    main()
