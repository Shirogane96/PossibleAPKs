import csv
import hashlib
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://f-droid.org/api/v1/packages/{}"
REPO = "https://f-droid.org/repo/{}_{}.apk"
OUT = Path("apks")
LOG = Path("corpus_log.csv")
FIELDS = ["package", "version_name", "version_code", "source_url", "sha256", "downloaded_at_utc", "reason"]


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_targets(path):
    targets = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        pkg, _, reason = line.partition(",")
        targets.append((pkg.strip(), reason.strip()))
    return targets


def already_logged():
    if not LOG.exists():
        return set()
    with open(LOG, newline="") as f:
        return {row["package"] for row in csv.DictReader(f)}


def fetch(pkg, reason):
    meta = requests.get(API.format(pkg), timeout=30)
    meta.raise_for_status()
    info = meta.json()
    code = info["suggestedVersionCode"]
    name = next((p["versionName"] for p in info["packages"] if p["versionCode"] == code), "")
    url = REPO.format(pkg, code)
    dest = OUT / f"{pkg}_{code}.apk"
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return {
        "package": pkg,
        "version_name": name,
        "version_code": code,
        "source_url": url,
        "sha256": sha256_of(dest),
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reason": reason,
    }


def main():
    targets_file = sys.argv[1] if len(sys.argv) > 1 else "packages.txt"
    OUT.mkdir(exist_ok=True)
    done = already_logged()
    new_log = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_log:
            writer.writeheader()
        for pkg, reason in load_targets(targets_file):
            if pkg in done:
                print(f"skip   {pkg} (already logged)")
                continue
            try:
                row = fetch(pkg, reason)
            except requests.RequestException as e:
                print(f"FAILED {pkg}: {e}")
                continue
            writer.writerow(row)
            f.flush()
            print(f"ok     {pkg} {row['version_name']}")
            time.sleep(1)


if __name__ == "__main__":
    main()
