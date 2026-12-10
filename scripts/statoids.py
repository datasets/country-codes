#!/usr/bin/env python
# -*- coding: utf-8 -*-
import json
import codecs
import collections
import copy
import urllib.request

from lxml import html

country_info = json.loads(open("data/iso4217.json").read())

def find_country_by_key(country_info, ckey):
    for country in country_info:
        if country.get("ISO3166-1-Alpha-3") == ckey:
            return country
    return None

def capitalize_country_name(name):
    # replace all-caps name with capitalized country name
    cap_list = []
    always_lower = ['AND', 'THE', 'OF', 'PART', 'DA', 'DE', 'ET', 'DU', 'DES', 'LA']
    for w in name.split():
        if w == 'MCDONALD':
            cap_list.append('McDonald')
        if w.find('.') > 0:
            cap_list.append(w.upper())
            continue
        if w.find('\'') > 0:
            # d'Ivoire instead of D'ivoire
            s = w.split('\'')
            if len(s[0]) == 1:
                cap_list.append(s[0].lower() + '\'' + s[1].capitalize())
                continue
        if w.find('-') > 0:
            # Timor-Leste instead of Timor-leste
            cap_list.append('-'.join([b.capitalize() for b in w.split('-')]))
            continue

        if w.startswith('('):
            w = w.replace('(', '')
            if w in always_lower:
                w = w.lower()
            else:
                w = w.capitalize()
            cap_list.append('(' + w)
            continue

        if w[-1] == ')':
            w = w.replace(')', '')
            if w in always_lower:
                w = w.lower()
            else:
                w = w.capitalize()
            cap_list.append(w + ')')
            continue

        if w in always_lower:
            cap_list.append(w.lower())
            continue
        cap_list.append(w.capitalize())

    capitalized = " ".join(cap_list)
    return capitalized


def process_statoids_row(tr):
    row = []
    for td in tr.iterchildren():
        if len(td.getchildren()) == 0:
            row.append(td.text_content())
            continue
        if len(td.keys()) > 0:
            if td.get('colspan') is not None:
                # if a cell is taking up more than one column,
                # append the same number of blanks to the row
                assert td.get('colspan').isdigit()
                for _ in range(int(td.get('colspan'))):
                    row.append('')
                continue
        if len(td.getchildren()) > 1:
            if td.find('.//br') is not None:
                if ((len(row) > 1) and (row[1] == "DO")):
                    # TIL dominican republic has three dialing codes
                    # td.text_content() is '1-8091-8291-849'
                    # so split into list of 5 chars each and join with commas
                    row.append(','.join(map(''.join, zip(*[iter(td.text_content())]*5))))
                    continue
        if ((len(row) > 1) and (row[1] in ["SH", "RS"])):
            # Saint Helena and Serbia dial cells have anchors to footnotes
            # so just append the number
            if td.text_content()[:3].isdigit():
                code = td.text_content().split(' ')[0]
                row.append(code)
                continue
        if len(td.getchildren()) == 1:
            if td.find('.//br') is not None:
                if len(td.getchildren()) == 1:
                    if td.getchildren()[0].tag == 'br':
                        td.text = td.text + "," + td.getchildren()[0].tail
                        row.append(td.text)
                        continue
            if td.find("code") is not None:
                # some cells contain more than one code,
                # so append a list also containing the code
                # that appears after the child element (<br>)
                if len(td.find("code").getchildren()) > 0:
                    if td.find('.//br') is not None:
                        row.append(td.find('code').text + ',' + td.find('.//br').tail)
                        continue
                    if td.find('.//a') is not None:
                        anchor = td.find('.//a')
                        # UK has 4 FIFA codes
                        if row[1] == "GB":
                            assert anchor.text == "1"
                            row.append("ENG,NIR,SCO,WAL")
                            continue
                        # MARC treats United States Minor Outlying Islands
                        # as five countries
                        if row[1] == "UM":
                            assert anchor.text == "b"
                            row.append("ji,xf,wk,uc,up")
                            continue
                # some cells contain anchor to footnote,
                # so append only the content of the code element
                row.append(td.find("code").text)
                continue
            else:
                if td.find('.//a') is not None:
                    anchor = td.find('.//a')
                    # FIPS treats United States Minor Outlying Islands
                    # as nine countries
                    if len(row) > 1 and row[1] == "UM":
                        assert anchor.text == "a"
                        row.append("FQ,HQ,DQ,JQ,KQ,MQ,BQ,LQ,WQ")
                        continue
        row.append(td.text_content())
    return row


def cell_text(td):
    """Text of a cell, retaining comma-separated code boundaries and no footnotes.

    Statoids marks footnotes with links such as ROS<a href="#note3">3</a>;
    text_content() would keep the marker and give 'ROS3'. Drop those links
    (keeping any text after them) and trim the trailing space they leave.
    """
    notes = td.xpath('.//a[starts-with(@href, "#note")]')
    breaks = td.xpath('.//br')
    if not notes and not breaks:
        return td.text_content()
    td = copy.deepcopy(td)
    for a in td.xpath('.//a[starts-with(@href, "#note")]'):
        a.drop_tree()
    # text_content() drops <br> boundaries: GZ<br>WE must not become GZWE.
    for br in td.xpath('.//br'):
        br.tail = "," + (br.tail or "")
    text = td.text_content()
    return text.rstrip(' ') if notes else text


statoids_url = "http://www.statoids.com/wab.html"
print('Fetching other country codes...')
content = urllib.request.urlopen(statoids_url).read()
doc = html.fromstring(content)

# i dislike some of statoid's column names, so here i have renamed
# a few to be more descriptive
column_names = ["Entity", "ISO3166-1-Alpha-2", "ISO3166-1-Alpha-3",
                "ISO3166-1-numeric", "ITU", "FIPS", "IOC", "FIFA", "DS",
                "WMO", "GAUL", "MARC", "Dial", "is_independent"]
alpha2_key = "ISO3166-1-Alpha-2"
keyed_by = "ISO3166-1-Alpha-3"

# dict to hold dicts of all table rows
table_rows = {}

for tr in doc.find_class('e') + doc.find_class('o'):
    row = [cell_text(td) for td in tr.iterchildren()]
    row_dict = collections.OrderedDict(zip(column_names, row))
    row_dict.pop('Entity')
    fifa = row_dict.get('FIFA')
    if fifa is not None:
        # Statoids leaves the cell blank (a non-breaking space) for no code.
        fifa = fifa.strip()
        if row_dict[alpha2_key] == 'GB' and fifa == '':
            # Footnote 1: the UK is covered by ENG, NIR, SCO and WAL.
            fifa = 'ENG,NIR,SCO,WAL'
        row_dict['FIFA'] = fifa
    table_rows.update({row_dict[alpha2_key]: row_dict})

# iterate through all the table_rows
# TODO this assumes that statoids will have all of
# the items that are pulled from iso.org
for alpha2, info in table_rows.items():
    # ignore this crap that was parsed from other tables on the page
    if alpha2 in ['', 'Codes', 'Codes Codes', 'Codes Codes Codes']:
        continue
    cinfo = info

    # add combined dict to global (pun intented) data structure
    ckey = cinfo[keyed_by]
    country = country_info.get(ckey)
    if country:
        country.update(cinfo)
        country_info.update({ckey: country})
    else:
        print('NOT FOUND', cinfo)
        country_info.update({ckey: cinfo})

# Write updated country_info back to the JSON file
output_filename = "data/statoids.json"
with open(output_filename, mode='w', encoding='utf-8') as f:
    json.dump(country_info, f, ensure_ascii=False, indent=2)

