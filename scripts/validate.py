#!/usr/bin/env python3
"""Fail closed: check data/country-codes.csv before the workflow commits it.

Checks:
  - the file exists, has no BOM and no HTML / error-page text
  - it parses as CSV and its header equals the field names in datapackage.yml
  - every row has the right number of fields
  - the row count is at least MIN_ROWS and at least FLOOR of the row count
    in the baseline git ref (default HEAD, the last committed data)
  - ISO3166-1-Alpha-2 is unique and no more than MAX_REMOVED of the
    baseline's codes have disappeared
  - per-field patterns and required (non-empty) fields, including FIFA
    (3-letter codes, no footnote markers such as ROS3 or TAH2) and Dial

Exits non-zero on any failure, so the workflow step goes red and nothing
is committed.

usage: python3 scripts/validate.py [--root DIR] [--baseline-ref REF]
"""
import argparse
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

import yaml

PATH = "data/country-codes.csv"
MIN_ROWS = 240
FLOOR = 0.9  # new row count must be >= 90% of the baseline's
MAX_REMOVED = 0.05  # at most 5% of the baseline's keys may disappear
KEY = "ISO3166-1-Alpha-2"

# Text that means a server error page was saved as data.
BAD_CONTENT = re.compile(
    r"error code|<html|<!doctype|<body|cloudflare|access denied|too many requests|rate limit",
    re.IGNORECASE,
)

# Value must match in full when non-empty.
PATTERNS = {
    "ISO3166-1-Alpha-2": r"[A-Z]{2}",
    "ISO3166-1-Alpha-3": r"[A-Z]{3}",
    "ISO3166-1-numeric": r"\d{1,3}",
    # One code, or several for GB (ENG,NIR,SCO,WAL). Never a footnote
    # marker (ROS3, TAH2, 1) or a non-breaking space.
    "FIFA": r"[A-Z]{3}(,[A-Z]{3})*",
    # 44, 1-684, 1-809,1-829,1-849. Never a footnote marker (290 n).
    # Statoids writes a non-breaking space where there is no code.
    "Dial": r"\d+(-\d+)?(,\d+(-\d+)?)*|\xa0",
}

REQUIRED = ["ISO3166-1-Alpha-2", "ISO3166-1-Alpha-3", "ISO3166-1-numeric", "CLDR display name"]


def baseline_text(ref, path, root):
    try:
        return subprocess.run(
            ["git", "show", f"{ref}:{path}"],
            capture_output=True, text=True, check=True, cwd=root,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def data_rows(text):
    rows = list(csv.reader(io.StringIO(text)))
    return [r for r in rows[1:] if r]


def check(root, ref):
    pkg = yaml.safe_load((root / "datapackage.yml").read_text(encoding="utf-8"))
    res = next(r for r in pkg["resources"] if r["path"] == PATH)
    fields = [f["name"] for f in res["schema"]["fields"]]
    file = root / PATH
    if not file.is_file():
        return [f"{PATH}: missing"]
    text = file.read_text(encoding="utf-8")
    errors = []

    if "﻿" in text:
        errors.append(f"{PATH}: contains a byte order mark")
    m = BAD_CONTENT.search(text)
    if m:
        errors.append(f"{PATH}: looks like an error page (found {m.group(0)!r})")

    rows = list(csv.reader(io.StringIO(text)))
    if not rows or rows[0] != fields:
        errors.append(f"{PATH}: header {rows[0] if rows else None} != schema {fields}")
        return errors
    body = [r for r in rows[1:] if r]

    for i, row in enumerate(body, start=2):
        if len(row) != len(fields):
            errors.append(f"{PATH}:{i}: {len(row)} fields, expected {len(fields)}")
            continue
        rec = dict(zip(fields, row))
        for f in REQUIRED:
            if not rec[f].strip():
                errors.append(f"{PATH}:{i}: empty {f}")
        for f, pat in PATTERNS.items():
            if rec[f] and not re.fullmatch(pat, rec[f]):
                errors.append(f"{PATH}:{i} ({rec[KEY]}): {f}={rec[f]!r} does not match {pat!r}")
        if len(errors) > 20:
            errors.append(f"{PATH}: too many errors, stopping")
            return errors

    keys = [r[fields.index(KEY)] for r in body if len(r) == len(fields)]
    dups = sorted({k for k in keys if keys.count(k) > 1})
    if dups:
        errors.append(f"{PATH}: duplicate {KEY}: {dups[:10]}")

    n = len(body)
    if n < MIN_ROWS:
        errors.append(f"{PATH}: {n} rows, minimum is {MIN_ROWS}")
    base = baseline_text(ref, PATH, root) if ref else None
    if ref and base is None:
        errors.append(f"{PATH}: cannot read baseline {ref}:{PATH} (use --baseline-ref '' to skip)")
    if base is not None:
        b = len(data_rows(base))
        if n < FLOOR * b:
            errors.append(f"{PATH}: {n} rows, below {FLOOR:.0%} of {b} in {ref}")
        bh = next(csv.reader(io.StringIO(base)), [])
        if KEY in bh:
            old = {r[bh.index(KEY)] for r in data_rows(base) if len(r) == len(bh)}
            removed = sorted(old - set(keys))
            if removed:
                print(f"     {PATH}: {len(removed)} {KEY} removed since {ref}: {removed[:10]}")
            if old and len(removed) > MAX_REMOVED * len(old):
                errors.append(f"{PATH}: {len(removed)} of {len(old)} {KEY} values removed since {ref}")
    else:
        b = "n/a"

    print(f"{'FAIL' if errors else 'ok  '} {PATH}: {n} rows (baseline {b})")
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".", help="directory holding datapackage.yml and data/")
    ap.add_argument("--baseline-ref", default="HEAD", help="git ref to compare row counts against ('' to skip)")
    args = ap.parse_args()
    errors = check(Path(args.root), args.baseline_ref)
    if errors:
        print("\nValidation FAILED, not committing:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    print("Validation passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
