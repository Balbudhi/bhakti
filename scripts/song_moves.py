"""Songs whose address changed. A move keeps the permanent queue ID and redirects the old address."""
import hashlib
import json
from pathlib import Path

MOVES = Path(__file__).resolve().parents[1] / "data" / "song_moves.json"


def moves():
    """{old slug: current slug}; every old slug points straight at a current one."""
    found = json.loads(MOVES.read_text()) if MOVES.is_file() else {}
    if set(found) & set(found.values()) or len(set(found.values())) != len(found):
        raise ValueError("song_moves.json: each old address needs its own current address")
    return found


def merges(root=MOVES.parents[1]):
    """A duplicate listing has its own historical identity. Never rename the survivor."""
    path = root / "data/song_merges.json"
    found = json.loads(path.read_text()) if path.is_file() else {}
    renamed = moves()
    if set(found) & set(found.values()) or (set(found) | set(found.values())) & (set(renamed) | set(renamed.values())):
        raise ValueError("song_merges.json: duplicate listings must point directly to independent songs")
    return found


def queue_id(slug):
    """The ID saved in queues and shared links, always derived from the song's first slug."""
    first = next((old for old, new in moves().items() if new == slug), slug)
    return hashlib.blake2s(first.encode(), digest_size=4).hexdigest()


def redirect_page(slug, site="https://bhakti.eeshan.xyz"):
    """A page for the old address that keeps a shared queue in the link."""
    path = f"/songs/{slug}/"
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Bhakti</title>\n'
            f'<link rel="canonical" href="{site}{path}">\n'
            f'<script>location.replace({json.dumps(path)} + location.search + location.hash)</script>\n'
            f'<noscript><meta http-equiv="refresh" content="0; url={path}"></noscript>\n'
            f'</head><body><a href="{path}">Open the song</a></body></html>\n')
