import csv
from pathlib import Path

try:
    from loguru import logger
    logger.remove()
except ImportError:
    pass

try:
    from androguard.core.apk import APK
except ImportError:
    from androguard.core.bytecodes.apk import APK

NS = "{http://schemas.android.com/apk/res/android}"
APK_DIR = Path("apks")
OUT = Path("entry_points.csv")
FIELDS = ["apk", "package", "component", "exported", "launcher", "permission", "deep_link", "schemes", "hosts"]


def attr(el, name):
    return el.get(NS + name)


def inspect(path):
    apk = APK(str(path))
    manifest = apk.get_android_manifest_xml()
    package = apk.get_package()
    rows = []
    for tag in ("activity", "activity-alias"):
        for el in manifest.iter(tag):
            filters = list(el.iter("intent-filter"))
            declared = attr(el, "exported")
            exported = (declared == "true") if declared is not None else bool(filters)
            launcher = False
            deep_link = False
            schemes, hosts = set(), set()
            for f in filters:
                actions = {attr(a, "name") for a in f.iter("action")}
                cats = {attr(c, "name") for c in f.iter("category")}
                data = list(f.iter("data"))
                if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
                    launcher = True
                if "android.intent.category.BROWSABLE" in cats and any(attr(d, "scheme") for d in data):
                    deep_link = True
                for d in data:
                    if attr(d, "scheme"):
                        schemes.add(attr(d, "scheme"))
                    if attr(d, "host"):
                        hosts.add(attr(d, "host"))
            rows.append({
                "apk": path.name,
                "package": package,
                "component": attr(el, "name"),
                "exported": exported,
                "launcher": launcher,
                "permission": attr(el, "permission") or "",
                "deep_link": deep_link,
                "schemes": ";".join(sorted(schemes)),
                "hosts": ";".join(sorted(hosts)),
            })
    return rows


def main():
    all_rows = []
    for path in sorted(APK_DIR.glob("*.apk")):
        try:
            rows = inspect(path)
        except Exception as e:
            print(f"FAILED {path.name}: {e}")
            continue
        exported = [r for r in rows if r["exported"] and not r["launcher"]]
        links = [r for r in rows if r["deep_link"]]
        print(f"{rows[0]['package'] if rows else path.name}: {len(exported)} exported (non-launcher), {len(links)} deep-link")
        all_rows.extend(r for r in rows if r["exported"])
    with open(OUT, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
