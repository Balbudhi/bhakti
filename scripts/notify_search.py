#!/usr/bin/env python3
"""Tell search engines which song pages a deployment added, changed or removed.

IndexNow is free and needs no account: the site serves a public key file, and one
request reaches Bing, Yandex and the other participants. Google does not take part.

  python3 scripts/notify_search.py --install-key        # only in deployment, with INDEXNOW_KEY
  python3 scripts/notify_search.py --before OLD_SW.js   # after a deployment
  python3 scripts/notify_search.py --all                # every page, after changing how titles are written

Add --dry-run to list the pages without sending anything.
"""
import argparse
import json
import os
import re
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
HOST = "bhakti.eeshan.xyz"
SITE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"


def song_versions(worker):
    """Each published song's text version, from the release map that opens sw.js."""
    start = worker.index("{", worker.index("const BHAKTI_RELEASE = "))
    paths = json.JSONDecoder().raw_decode(worker, start)[0]["paths"]
    return {path.split("/")[2]: url for path, url in paths.items()
            if path.startswith("/songs/") and path.endswith("/data.js")}


def changed_pages(before, after):
    """Changed songs only: a new stylesheet or player release changes no song."""
    slugs = sorted(slug for slug in before.keys() | after.keys() if before.get(slug) != after.get(slug))
    home = [f"{SITE}/"] if before.keys() != after.keys() else []
    return home + [f"{SITE}/songs/{slug}/" for slug in slugs]


def wait_for_key(key, attempts=12):
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(f"{SITE}/{key}.txt", timeout=10) as response:
                if response.read().decode().strip() == key:
                    return
        except (urllib.error.URLError, TimeoutError):
            pass
        if attempt + 1 < attempts:
            time.sleep(10)
    raise RuntimeError("the key file is not live, so search engines would refuse the notice")


def send(pages, key):
    body = json.dumps({"host": HOST, "key": key, "keyLocation": f"{SITE}/{key}.txt", "urlList": pages}).encode()
    request = urllib.request.Request(ENDPOINT, body, {"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status


def main(arguments):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--install-key", action="store_true")
    scope.add_argument("--before", type=Path, help="the sw.js that was live before this deployment")
    scope.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args(arguments)
    key = os.environ.get("INDEXNOW_KEY")
    if not options.dry_run:
        if not key:
            print("No IndexNow configuration. Skipping search notification.")
            return 0
        if not re.fullmatch(r"[A-Za-z0-9-]{8,128}", key):
            parser.error("Invalid IndexNow verification key")
    if options.install_key:
        if not options.dry_run:
            with (ROOT / "_site" / f"{key}.txt").open("x") as stream:
                stream.write(key)
        return 0
    after = song_versions((ROOT / "_site" / "sw.js").read_text())
    if options.all:
        pages = [f"{SITE}/"] + [f"{SITE}/songs/{slug}/" for slug in sorted(after)]
    elif not options.before.is_file():
        print("The previous release is unknown; nothing sent. Use --all if songs changed.")
        return 0
    else:
        pages = changed_pages(song_versions(options.before.read_text()), after)
    if not pages:
        print("No song changed; nothing to send.")
        return 0
    if options.dry_run:
        print("\n".join(pages))
        return 0
    wait_for_key(key)
    print(f"IndexNow accepted {len(pages)} pages (HTTP {send(pages, key)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
