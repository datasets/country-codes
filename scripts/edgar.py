#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Save the SEC's list of country codes (EDGAR) to a CSV file."""

import csv
import urllib.request

from lxml import html

import config

# The SEC accepts scripts that name themselves and give a contact address:
# https://www.sec.gov/os/accessing-edgar-data
SEC_USER_AGENT = 'DataHub Research hello@datahub.io'


def run():
    req = urllib.request.Request(config.EDGAR_URL, headers={'User-Agent': SEC_USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        page = html.fromstring(resp.read().decode('utf-8'))

    data = []
    for row in page.xpath('(//table)[1]//tr'):
        cells = [' '.join(td.text_content().split()) for td in row.xpath('./td')]
        # US states come first; the countries start at Afghanistan
        if len(cells) > 1 and (data or cells[:2] == ['B2', 'AFGHANISTAN']):
            data.append(cells[:2])

    if len(data) < 200:
        raise SystemExit(f'EDGAR: only {len(data)} countries found; has the SEC page changed?')

    with open(config.EDGAR_FILE_NAME, 'w', newline='', encoding='utf-8') as csv_file:
        csv_writer = csv.writer(csv_file, lineterminator='\n')
        csv_writer.writerow(config.EDGAR_HEADERS)
        csv_writer.writerows(data)


if __name__ == '__main__':
    run()
