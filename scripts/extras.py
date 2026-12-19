#!/usr/bin/env python3
"""
Add currency symbol and time zone columns to data/country-codes.csv (last step of the Makefile).

  currency_symbol  CLDR's narrow English symbol for each ISO 4217 currency (e.g. "$", "€", "kr"),
                   falling back to its standard symbol; blank where CLDR gives only the code.
                   Countries with two currencies get two symbols, comma-separated, in the same order
                   (the code stands in where one of the two has no symbol).
  timezones        IANA time zones for the country (tz database zone.tab), space-separated.
  utc_offsets      Distinct UTC offsets those zones use over the 12 months after the build, sampled
                   weekly, so daylight saving time is included (e.g. "UTC-05:00 UTC-04:00").
"""
import csv
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
import zoneinfo
from zoneinfo import ZoneInfo

import tzdata

CLDR_CURRENCIES_URL = 'https://raw.githubusercontent.com/unicode-org/cldr-json/refs/heads/main/cldr-json/cldr-numbers-full/main/en/currencies.json'
PATH = 'data/country-codes.csv'


def currency_symbols():
    req = urllib.request.Request(CLDR_CURRENCIES_URL, headers={'User-Agent': 'datahub-commons-refresh/1.0 (+https://github.com/datasets; hello@datahub.io)'})
    currencies = json.loads(urllib.request.urlopen(req, timeout=60).read())['main']['en']['numbers']['currencies']
    symbols = {}
    for code, info in currencies.items():
        symbol = info.get('symbol-alt-narrow') or info.get('symbol') or ''
        symbols[code] = '' if symbol == code else symbol
    return symbols


def zones_by_country():
    zones = {}
    with open(os.path.join(os.path.dirname(tzdata.__file__), 'zoneinfo', 'zone.tab'), encoding='utf-8') as f:
        for line in f:
            if line.startswith('#') or not line.strip():
                continue
            code, _, zone = line.split('\t')[:3]
            zones.setdefault(code, []).append(zone.strip())
    return zones


def fmt(offset):
    minutes = int(offset.total_seconds() // 60)
    sign = '+' if minutes >= 0 else '-'
    return f'UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}'


def run():
    symbols = currency_symbols()
    zones = zones_by_country()
    # Read zone rules from the pip tzdata package only, the same release as zone.tab, not the system's copy
    zoneinfo.reset_tzpath([])
    now = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    moments = [now + timedelta(days=7 * i) for i in range(53)]

    with open(PATH, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fields = [c for c in reader.fieldnames if c not in ('currency_symbol', 'timezones', 'utc_offsets')]
        rows = list(reader)

    for row in rows:
        codes = [c.strip() for c in row['ISO4217-currency_alphabetic_code'].split(',') if c.strip()]
        found = [symbols.get(c, '') for c in codes]
        # With two currencies, show the code where one has no symbol, so the list stays aligned
        row['currency_symbol'] = ','.join(s or c for s, c in zip(found, codes)) if any(found) else ''
        tz = zones.get(row['ISO3166-1-Alpha-2'], [])
        row['timezones'] = ' '.join(tz)
        offsets = sorted({ZoneInfo(z).utcoffset(m) for z in tz for m in moments}) if tz else []
        row['utc_offsets'] = ' '.join(fmt(o) for o in offsets)

    with open(PATH, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields + ['currency_symbol', 'timezones', 'utc_offsets'], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    run()
