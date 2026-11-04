# -*- coding: utf-8 -*-
"""Pull ACN-Data sessions for one site and store them as a CSV plus a metadata sidecar.

The dataset is free but the API needs a token: register at https://ev.caltech.edu/register,
then read the token at https://ev.caltech.edu/login. Pass it as --token or set ACN_TOKEN.

Two deliberate choices:
  * the token is never written to disk, only read from the environment or the command line;
  * the raw payload is kept (JSON) next to the CSV so a re-parse never needs another download.

Usage
-----
    set ACN_TOKEN=xxxxxxxx
    python scripts/fetch_acn.py --site caltech
    python scripts/fetch_acn.py --site jpl --start 2019-01-01 --end 2019-03-01

Output
------
    data/raw/acn-<site>/sessions-<site>.json      raw API records
    data/raw/acn-<site>/sessions-<site>.csv       flat table, one row per session
    data/raw/acn-<site>/sessions-<site>.meta.json row count, SHA-256 of both files, query
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
API = "https://ev.caltech.edu/api/v1/sessions/"

COLUMNS = [
    "sessionID", "siteID", "stationID", "spaceID", "clusterID", "userID",
    "connectionTime", "disconnectTime", "doneChargingTime", "kWhDelivered", "timezone",
]


def build_url(site: str, page: int, start: str | None, end: str | None) -> str:
    args = {"page": page}
    conds = []
    if start:
        conds.append(f'connectionTime>="{start}"')
    if end:
        conds.append(f'connectionTime<="{end}"')
    if conds:
        args["where"] = " and ".join(conds)
    return API + urllib.parse.quote(site) + "?" + urllib.parse.urlencode(args, quote_via=urllib.parse.quote)


def fetch_page(url: str, token: str, retries: int = 3) -> tuple[list[dict], int]:
    last = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "User-Agent": "sp1-fetch-acn/1.0",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.load(resp)
                total = int(resp.headers.get("x-total-count", -1))
                # the API paginates the sessions under a key that has changed between versions
                if isinstance(payload, dict):
                    for key in ("_items", "items", "data", "sessions"):
                        if key in payload:
                            return payload[key], total
                    return [], total
                return payload, total
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise SystemExit(
                    "HTTP {}: the token was rejected.\n"
                    "Check it at https://ev.caltech.edu/login — a token, not your account password."
                    .format(exc.code))
            last = exc
        except urllib.error.URLError as exc:
            last = exc
        if attempt < retries:
            time.sleep(2 * attempt)
    raise SystemExit(f"giving up after {retries} attempts: {last}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Download ACN-Data sessions for one site.")
    ap.add_argument("--site", default="caltech", choices=["caltech", "jpl", "office001"])
    ap.add_argument("--token", default=os.environ.get("ACN_TOKEN", ""))
    ap.add_argument("--start", default=None, help="ISO date/time lower bound on connectionTime")
    ap.add_argument("--end", default=None, help="ISO date/time upper bound on connectionTime")
    ap.add_argument("--max-pages", type=int, default=0, help="0 means until the API is exhausted")
    args = ap.parse_args()

    if not args.token:
        print("No token. Register at https://ev.caltech.edu/register, read it at "
              "https://ev.caltech.edu/login, then set ACN_TOKEN or pass --token.",
              file=sys.stderr)
        return 2

    out_dir = RAW / f"acn-{args.site}"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    page = 1
    total = -1
    while True:
        url = build_url(args.site, page, args.start, args.end)
        items, total = fetch_page(url, args.token)
        if not items:
            break
        rows.extend(items)
        print(f"page {page}: +{len(items)} sessions (total so far {len(rows)}"
              + (f" of {total}" if total >= 0 else "") + ")")
        if args.max_pages and page >= args.max_pages:
            break
        if total >= 0 and len(rows) >= total:
            break
        page += 1
        time.sleep(0.4)          # be polite: the API is shared

    json_path = out_dir / f"sessions-{args.site}.json"
    csv_path = out_dir / f"sessions-{args.site}.csv"
    meta_path = out_dir / f"sessions-{args.site}.meta.json"

    json_path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in COLUMNS})

    meta = {
        "source": "ACN-Data (Caltech Adaptive Charging Network), https://ev.caltech.edu/dataset",
        "site": args.site,
        "query": {"start": args.start, "end": args.end},
        "rows": len(rows),
        "reported_total": total,
        "files": {
            json_path.name: {"bytes": json_path.stat().st_size, "sha256": sha256(json_path)},
            csv_path.name: {"bytes": csv_path.stat().st_size, "sha256": sha256(csv_path)},
        },
        "cite": ("Lee, Li and Low, ACN-Data: Analysis and Applications of an Open EV Charging "
                 "Dataset, e-Energy '19"),
        "notes": [
            "Timestamps are RFC 1123 strings in UTC; the site timezone is in the timezone column.",
            "The web interface had a timezone bug before 2019-10-10; the API was not affected.",
            "userID is absent for sessions not claimed through the mobile app.",
        ],
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"\nwrote {csv_path.relative_to(ROOT)} ({len(rows)} rows) and {meta_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
