"""Query public dependency advisories with package names and versions only."""

from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
import re

import httpx
from packaging.version import Version

from common import HOME, REPO, read, write

ENDPOINT = "https://api.osv.dev/v1/querybatch"


def inventory():
    items = {}
    for file in ("requirements.txt", "vendor/requirements-gateway.txt"):
        for line in (REPO / file).read_text(encoding="utf-8").splitlines():
            match = re.match(r"^([A-Za-z0-9][\w.-]*)(?:==|\s+@\s+)", line)
            if not match:
                continue
            name = match[1]
            try:
                installed = Version(version(name)).public
            except PackageNotFoundError:
                installed = line.split("==", 1)[1].strip() if "==" in line else None
            if installed:
                items[("PyPI", name, installed)] = "application environment"
    lock = read(REPO / "frontend" / "package-lock.json")
    for path, package in lock["packages"].items():
        if path.startswith("node_modules/") and package.get("version"):
            name = package.get("name") or path.rsplit("node_modules/", 1)[-1]
            items[("npm", name, package["version"])] = "development or optional" if package.get("dev") or package.get("optional") else "runtime"
    return sorted(items.items())


def run():
    items = inventory()
    queries = [{"package": {"ecosystem": ecosystem, "name": name}, "version": release}
               for (ecosystem, name, release), _ in items]
    receipt = {"checked_utc_date": datetime.now(UTC).date().isoformat(), "service": ENDPOINT,
               "coverage": "Installed Python pins and npm lockfile. Pinned local binaries and model weights are outside registry coverage.",
               "queries": len(queries), "status": "unavailable"}
    try:
        with httpx.Client(timeout=30, trust_env=False, follow_redirects=False) as client:
            pending, matched = list(enumerate(queries)), [[] for _ in items]
            while pending:
                response = client.post(ENDPOINT, json={"queries": [query for _, query in pending]}).raise_for_status().json()
                following = []
                for (index, query), result in zip(pending, response["results"], strict=True):
                    matched[index].extend(row["id"] for row in result.get("vulns", ()))
                    if token := result.get("next_page_token"):
                        following.append((index, {**query, "page_token": token}))
                pending = following
        receipt.update(status="complete", hits=[{"ecosystem": ecosystem, "package": name, "version": release,
                                                "scope": scope, "advisory_ids": sorted(set(ids))}
                                               for ((ecosystem, name, release), scope), ids in zip(items, matched, strict=True) if ids])
    except (httpx.HTTPError, ValueError, KeyError) as error:
        receipt["failure_class"] = type(error).__name__
    write(HOME / "advisories.json", receipt)
    print(f"OSV {receipt['status']}. Inventory {len(queries)} package versions. Matched packages {len(receipt.get('hits', []))}.")


if __name__ == "__main__":
    run()
