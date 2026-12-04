#!/usr/bin/env python3
"""
NASA Gallery Wallpaper (Linux / sway)

Picks a random image from NASA's image library, restricted to four archives:

  hubble   Hubble Space Telescope
  jwst     James Webb Space Telescope
  iss      International Space Station on orbit
  roman    Nancy Grace Roman Space Telescope

and only keeps images that are at least 1920x1080.

Usage:
  set_nasa_gallery_wallpaper.py [hubble|jwst|iss|roman] [--dry-run]

With no source it picks one of the four at random. --dry-run finds and prints
an image but does not download it or change the wallpaper.
"""

import csv
import hashlib
import json
import random
import re
import shutil
import ssl
import struct
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from linux_wallpaper import ALLOWED_EXTENSIONS, safe_extension, set_wallpaper

ssl_context = ssl.create_default_context()

NASA_IMAGES_API = "https://images-api.nasa.gov/search"
NASA_ASSET_API = "https://images-api.nasa.gov/asset/"

# Minimum acceptable size (1080p).
MIN_WIDTH = 1920
MIN_HEIGHT = 1080

MAX_DOWNLOADS = 5          # re-picks allowed if downloads turn out to be duplicates
MAX_PROBES = 40            # candidate images to size-check per run
HEADER_BYTES = 256 * 1024  # enough of a file to read its dimensions
TIMEOUT = 30

# Text that marks people / events / control rooms rather than imagery.
COMMON_EXCLUDE = (
    r"portrait|press conference|briefing|ceremony|interview|\bteam\b|"
    r"flight controller|conference|\bvisits?\b|reception|award|"
    r"simulat|mock-?up|training|news conference"
)

SOURCES = {
    "hubble": {
        "label": "Hubble Space Telescope",
        "queries": [
            "hubble space telescope", "hubble deep field", "hubble nebula",
            "hubble galaxy", "hubble image", "hubble star cluster",
        ],
        "include": r"hubble",
        "exclude": COMMON_EXCLUDE,
    },
    "jwst": {
        "label": "James Webb Space Telescope",
        "queries": [
            "james webb space telescope", "jwst", "webb telescope image",
            "webb nebula", "webb galaxy", "webb first images",
        ],
        "include": r"\bjwst\b|james webb|webb (space )?telescope",
        "exclude": COMMON_EXCLUDE,
    },
    "iss": {
        "label": "International Space Station on orbit",
        "queries": [
            "international space station", "ISS in orbit",
            "space station backdrop earth", "ISS solar arrays",
            "space station photographed from shuttle", "ISS undocking fly-around",
        ],
        "include": r"\biss\b|international space station",
        # nasa_id must look like imagery shot from orbit: crew photos (iss066e012345)
        # or shuttle fly-arounds of the station (sts102-714-078), not ground events
        "id": r"^(iss\d+e\d+|sts\d+-\d+-\d+)",
        # must look like orbital imagery, not a ground event
        "require": r"orbit|earth|backdrop|solar array|undock|fly-?around|photograph",
        "exclude": COMMON_EXCLUDE + r"|mission control|payload operations|"
                   r"neutral buoyancy|\borbit [0-9]",
    },
    "roman": {
        "label": "Nancy Grace Roman Space Telescope",
        "queries": [
            "Nancy Grace Roman Space Telescope", "Roman Space Telescope",
            "Roman Space Telescope spacecraft", "WFIRST",
        ],
        "include": r"roman space telescope|\bwfirst\b|roman telescope",
        "exclude": COMMON_EXCLUDE,
    },
}

ALIASES = {
    "webb": "jwst",
    "space-station": "iss",
    "station": "iss",
    "nancy": "roman",
    "nancy-grace-roman": "roman",
}

for _src in SOURCES.values():
    for _k in ("include", "require", "exclude", "id"):
        if _k in _src:
            _src[_k] = re.compile(_src[_k], re.IGNORECASE)

WALLPAPER_DIR = Path.home() / "nasa-wallpaper" / "images"
WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)

HISTORY_CSV = Path.home() / "nasa-wallpaper" / "history.csv"
OLD_HISTORY_JSON = Path.home() / "nasa-wallpaper" / "history.json"  # pre-CSV format

CSV_FIELDS = ["logged_at", "status", "source", "nasa_id", "title",
              "filename", "width", "height", "sha256", "url"]

# status "used"      = set as the wallpaper
# status "duplicate" = downloaded, matched an older file's hash, thrown away


# ---------------------------------------------------------------- history

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def append_history(row):
    """Append one row to history.csv (writes the header if the file is new)."""
    new = not HISTORY_CSV.exists() or HISTORY_CSV.stat().st_size == 0
    with open(HISTORY_CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def backfill_history():
    """First run only: build history.csv from images already on disk and the
    old history.json, so nothing downloaded before the CSV existed repeats."""
    if HISTORY_CSV.exists():
        return
    HISTORY_CSV.parent.mkdir(parents=True, exist_ok=True)
    logged = set()
    for meta in sorted(WALLPAPER_DIR.glob("*.json")):
        try:
            data = json.load(open(meta))
        except (OSError, ValueError):
            continue
        nasa_id = data.get("nasa_id", "")
        image = next((meta.with_suffix(e) for e in ALLOWED_EXTENSIONS
                      if meta.with_suffix(e).exists()), None)
        append_history({
            "logged_at": datetime.fromtimestamp(meta.stat().st_mtime).isoformat(timespec="seconds"),
            "status": "used",
            "source": data.get("source", ""),
            "nasa_id": nasa_id,
            "title": data.get("title", ""),
            "filename": image.name if image else "",
            "width": data.get("width", ""),
            "height": data.get("height", ""),
            "sha256": sha256_file(image) if image else "",
            "url": data.get("url", ""),
        })
        logged.add(nasa_id)
    if OLD_HISTORY_JSON.exists():
        try:
            old_ids = json.load(open(OLD_HISTORY_JSON))
        except (OSError, ValueError):
            old_ids = []
        for nasa_id in old_ids:
            if nasa_id not in logged:
                append_history({"status": "used", "nasa_id": nasa_id})
    if not HISTORY_CSV.exists():  # nothing to import: still create the file
        append_history({})
        HISTORY_CSV.write_text(",".join(CSV_FIELDS) + "\n")


def read_history():
    backfill_history()
    try:
        with open(HISTORY_CSV, newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def seen_ids():
    return {r["nasa_id"] for r in read_history() if r.get("nasa_id")}


def seen_hashes():
    return {r["sha256"] for r in read_history() if r.get("sha256")}

# ----------------------------------------------------------- image sizes

def jpeg_size(b):
    """(width, height) from the start of a JPEG, or None."""
    if b[:2] != b"\xff\xd8":
        return None
    sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB,
           0xCD, 0xCE, 0xCF}
    i, n = 2, len(b)
    while i + 9 < n:
        if b[i] != 0xFF:
            i += 1
            continue
        marker = b[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker in sof:
            h, w = struct.unpack(">HH", b[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None


def png_size(b):
    """(width, height) from the start of a PNG, or None."""
    if b[:8] != b"\x89PNG\r\n\x1a\n" or len(b) < 24:
        return None
    w, h = struct.unpack(">II", b[16:24])
    return w, h


def image_size(b):
    return jpeg_size(b) or png_size(b)


def probe_size(url):
    """Read just the start of a remote image and return its (w, h) or None."""
    req = urllib.request.Request(
        url, headers={"Range": f"bytes=0-{HEADER_BYTES - 1}",
                      "User-Agent": "nasa-wallpaper"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl_context) as r:
        return image_size(r.read(HEADER_BYTES))


def big_enough(size):
    """At least 1080p and landscape (a portrait shot would be cropped to a sliver)."""
    return (bool(size) and size[0] >= MIN_WIDTH and size[1] >= MIN_HEIGHT
            and size[0] >= size[1])


# ---------------------------------------------------------------- NASA API

def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nasa-wallpaper"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl_context) as r:
        return json.loads(r.read().decode())


def https(url):
    return "https://" + url[len("http://"):] if url.startswith("http://") else url


def search(source):
    """One random search for the source; returns a list of API items."""
    query = random.choice(source["queries"])
    for page in (random.randint(1, 3), 1):
        params = urllib.parse.urlencode(
            {"q": query, "media_type": "image", "page_size": 100, "page": page})
        try:
            items = http_json(f"{NASA_IMAGES_API}?{params}")["collection"]["items"]
        except Exception as e:  # network / HTTP / JSON
            print(f"Search failed ({query!r}, page {page}): {e}", file=sys.stderr)
            continue
        if items:
            print(f"Searched {query!r} (page {page}): {len(items)} results")
            return items
    return []


def item_matches(source, data):
    if "id" in source and not source["id"].search(data.get("nasa_id") or ""):
        return False
    text = " ".join([data.get("title") or "", data.get("description") or "",
                     " ".join(data.get("keywords") or [])])
    if not source["include"].search(text):
        return False
    if "require" in source and not source["require"].search(text):
        return False
    return not source["exclude"].search(text)


def original_url(nasa_id):
    """Best (largest) jpg/png for an asset: the original, else the large one."""
    items = http_json(NASA_ASSET_API + urllib.parse.quote(nasa_id))["collection"]["items"]
    hrefs = [i.get("href", "") for i in items]
    hrefs = [h for h in hrefs if h.lower().endswith(ALLOWED_EXTENSIONS)]
    for want in ("~orig", "~large"):
        for h in hrefs:
            if want in h:
                return https(h)
    return None


def pick_image(source_key, skip=frozenset()):
    """Find a matching image that is at least MIN_WIDTH x MIN_HEIGHT."""
    source = SOURCES[source_key]
    history = seen_ids() | set(skip)
    probes = 0

    for _ in range(4):  # up to four different searches
        items = [i for i in search(source)
                 if i.get("data") and item_matches(source, i["data"][0])]
        random.shuffle(items)
        print(f"  {len(items)} match the {source['label']} filter")

        for item in items:
            if probes >= MAX_PROBES:
                return None
            data = item["data"][0]
            nasa_id = data.get("nasa_id")
            if not nasa_id or nasa_id in history:
                continue
            probes += 1
            try:
                url = original_url(nasa_id)
                size = probe_size(url) if url else None
            except Exception as e:
                print(f"  skip {nasa_id}: {e}", file=sys.stderr)
                continue
            if not big_enough(size):
                print(f"  skip {nasa_id}: {size or 'unknown size'} < "
                      f"{MIN_WIDTH}x{MIN_HEIGHT}")
                continue
            return {
                "source": source_key,
                "url": url,
                "title": data.get("title", "NASA Image"),
                "description": data.get("description", ""),
                "date": data.get("date_created", ""),
                "nasa_id": nasa_id,
                "width": size[0],
                "height": size[1],
            }
    return None


def download_image(url, filename):
    """Download image from URL to local file"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "nasa-wallpaper"})
        tmp = Path(str(filename) + ".part")
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl_context) as r, \
                open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(filename)
        return True
    except Exception as e:
        print(f"Error downloading image: {e}", file=sys.stderr)
        return False


# -------------------------------------------------------------------- main

def parse_args(argv):
    dry_run = "--dry-run" in argv
    rest = [a for a in argv if a != "--dry-run"]
    if len(rest) > 1 or any(a.startswith("-") for a in rest):
        usage()
    if not rest:
        return random.choice(list(SOURCES)), dry_run
    key = ALIASES.get(rest[0].lower(), rest[0].lower())
    if key not in SOURCES:
        usage()
    return key, dry_run


def usage():
    print(f"Usage: {sys.argv[0]} [{'|'.join(SOURCES)}] [--dry-run]", file=sys.stderr)
    sys.exit(2)


def main():
    source_key, dry_run = parse_args(sys.argv[1:])
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
          f"Source: {SOURCES[source_key]['label']} "
          f"(min {MIN_WIDTH}x{MIN_HEIGHT})")

    skip = set()  # IDs rejected as duplicates during this run
    filename = None
    for attempt in range(1, MAX_DOWNLOADS + 1):
        image = pick_image(source_key, skip)
        if not image:
            print("Could not find a suitable image after several searches")
            sys.exit(1)

        print(f"Title: {image['title']}")
        print(f"NASA ID: {image['nasa_id']}")
        print(f"Size: {image['width']}x{image['height']}")
        print(f"URL: {image['url']}")

        if dry_run:
            print("Dry run: not downloading or changing the wallpaper.")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = WALLPAPER_DIR / f"nasa_{source_key}_{timestamp}{safe_extension(image['url'])}"
        print(f"Downloading to: {filename}")
        if not download_image(image["url"], filename):
            sys.exit(1)

        # Verify what we actually got.
        with open(filename, "rb") as f:
            got = image_size(f.read(HEADER_BYTES))
        if not big_enough(got):
            print(f"Downloaded file is {got}, below the minimum; discarding.", file=sys.stderr)
            filename.unlink(missing_ok=True)
            skip.add(image["nasa_id"])
            continue

        # Same picture under a different NASA ID? Compare file hashes.
        digest = sha256_file(filename)
        if digest in seen_hashes():
            print(f"Duplicate of an earlier wallpaper (sha256 {digest[:12]}...); "
                  f"rejecting and trying another.")
            filename.unlink(missing_ok=True)
            skip.add(image["nasa_id"])
            append_history({
                "logged_at": datetime.now().isoformat(timespec="seconds"),
                "status": "duplicate", "source": source_key,
                "nasa_id": image["nasa_id"], "title": image["title"],
                "width": image["width"], "height": image["height"],
                "sha256": digest, "url": image["url"],
            })
            continue

        break
    else:
        print("Only found duplicates; giving up for now.", file=sys.stderr)
        sys.exit(1)

    image["sha256"] = digest
    append_history({
        "logged_at": datetime.now().isoformat(timespec="seconds"),
        "status": "used", "source": source_key,
        "nasa_id": image["nasa_id"], "title": image["title"],
        "filename": filename.name,
        "width": image["width"], "height": image["height"],
        "sha256": digest, "url": image["url"],
    })

    print("Setting wallpaper...")
    set_wallpaper(str(filename))

    with open(filename.with_suffix(".json"), "w") as f:
        json.dump(image, f, indent=2)

    print("Done!")


if __name__ == "__main__":
    main()
