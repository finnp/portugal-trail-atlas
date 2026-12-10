"""Rebuild the local map snapshot. Pass a directory for source downloads."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unicodedata
from urllib.parse import urljoin
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import requests
from pyproj import Transformer
import shapely
from shapely.geometry import box, shape

ROOT = Path(__file__).resolve().parents[1]
WIKI = 'https://wiki.openstreetmap.org/wiki/Portugal/Percursos_Pedestres'
NE = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson'
# The wiki also uses PR followed directly by a municipal abbreviation (PRAGN).
PR_REFERENCE = re.compile(r'^(?:Ex\s+)?PRC?(?:\s*\d|[A-Z]{3}$)', re.I)
CLOSED = re.compile(r'\b(?:interdit[oa]|indispon[ií]vel|intransit[aá]vel|encerrad[oa]|desativad[oa]|abandonad[oa]|descontinuad[oa]|fechad[oa])\b', re.I)
RELATION = re.compile(r'(?:https?:)?//(?:www\.)?(?:openstreetmap\.org|osm\.org)/relation/([1-9]\d*)/?$')


def download(url, path):
    if not path.exists():
        response = requests.get(url, timeout=90, headers={'User-Agent': 'PortugalTrailAtlas/1.0 (public hiking directory snapshot)'})
        response.raise_for_status()
        temporary = path.with_suffix('.partial')
        temporary.write_bytes(response.content)
        temporary.replace(path)
    return path


def html(path):
    return BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if c.isalnum())


def normalized_code(value):
    # A decimal variant such as PR1.1 and the independent PR11 have different identities.
    value = re.sub(r'(?<=\d)-(?=\d)', '.', value.upper())
    return re.sub(r'[^A-Z0-9.]', '', value)


def clean(value):
    return ' '.join(value.split()).strip(' -"“”')


def rounded(geometry):
    # GeoJSON precision exceeds the display resolution at the highest useful zoom.
    return json.loads(shapely.to_geojson(shapely.set_precision(geometry, 0.00005)))


def boundaries(cache):
    features = []
    url = 'https://geo2.dgterritorio.gov.pt/caop/CAOP_Continente_2025-gpkg.zip'
    with ZipFile(download(url, cache / 'mainland.zip')) as archive:
        name = next(n for n in archive.namelist() if n.endswith('.gpkg'))
        path = cache / Path(name).name
        if not path.exists():
            path.write_bytes(archive.read(name))
    with sqlite3.connect(path) as con:
        rows = con.execute('select dtmn,municipio,distrito_ilha,geom from cont_municipios').fetchall()
    shapes = []
    for _, _, _, blob in rows:
        # The GeoPackage header precedes WKB with a variable-length envelope.
        envelope_bytes = [0,32,48,48,64][(blob[3] >> 1) & 7]
        shapes.append(shapely.from_wkb(blob[8+envelope_bytes:]))
    project = Transformer.from_crs(3763, 'EPSG:4326', always_xy=True).transform
    for (code, name, district, _), geometry in zip(rows, shapely.coverage_simplify(shapes, 85)):
        p = dict(id=code, name=name, district=district, trails=[])
        geom = shapely.transform(geometry, project, interleaved=False)
        features.append(dict(type='Feature', properties=p, geometry=rounded(geom)))
    assert len(features) == len({f['properties']['id'] for f in features}) == 278
    return features


def route_from_row(row):
    cells = row.find_all('td', recursive=False)
    if not cells or not PR_REFERENCE.match(cells[0].get_text(strip=True)):
        return None
    if len(cells) < 6:
        raise ValueError(f'Incomplete PR row: {row.get_text(" ", strip=True)}')
    code, name, _, _, distance, *remarks = [clean(cell.get_text(' ', strip=True)) for cell in cells]
    notes = ' '.join(remarks)
    icon = cells[2].select_one('img[src*="State_Foot"]')
    mapping = 'unknown'
    if icon:
        match = re.search(r'/State_Foot([0-4X]?)\.svg', icon['src'])
        if not match:
            raise ValueError(f'Unrecognized mapping symbol on {code}')
        mapping = match[1] or 'unknown'
    unavailable = mapping == 'X' or code.lower().startswith('ex ') or bool(CLOSED.search(notes))
    trail = dict(code=code, name=name, status='closed' if unavailable else 'listed')
    if mapping != 'unknown':
        trail['wikiRating'] = mapping
    for link in cells[3].select('a[href]'):
        relation = RELATION.fullmatch(link['href'])
        if relation:
            trail['relation'] = relation[1]
            break
    if distance:
        trail['distance'] = distance.replace(',', '.')
    form = re.search(r'\b(circular|linear)\b', notes, re.I)
    if form:
        trail['form'] = form[1].capitalize()
    return trail


def mainland(cache, features):
    doc = html(download(WIKI, cache / 'osm.html'))
    revision = urljoin(WIKI, doc.select_one('#t-permalink a')['href'])
    properties = [f['properties'] for f in features]
    places = {(normalized(p['district']), normalized(p['name'])): p for p in properties}
    start = doc.select_one('.mw-parser-output h4#Portugal_Continental')
    if not start or start.find_previous('h3').get('id') != 'Pequenas_Rotas':
        raise ValueError('Mainland Pequenas Rotas section missing')
    seen = set()
    relation_names = {}
    district = place = None
    for node in start.find_all_next(['h2', 'h3', 'h4', 'h5', 'p', 'table']):
        if node.name in ('h2', 'h3', 'h4'):
            break
        if node.find_parent('table'):
            continue
        if node.name == 'h5':
            district = normalized(node.get_text(strip=True))
            place = None
        elif node.name == 'p' and district and node.get_text(strip=True):
            key = (district, normalized(node.get_text(' ', strip=True)))
            place = places[key]
            seen.add(key)
        elif node.name == 'table':
            if place is None:
                raise ValueError('Route table without a municipality')
            for row in node.select('tr'):
                trail = route_from_row(row)
                if trail is None or trail in place['trails']:
                    continue
                place['trails'].append(trail)
                if 'relation' in trail:
                    relation_names.setdefault(trail['relation'], set()).add(normalized(trail['name']))
    if seen != set(places):
        raise ValueError(f'Missing municipality headings: {set(places) - seen}')
    # A wiki cell can reuse another route's relation by mistake. Keep both
    # named routes and omit the ambiguous route link.
    for place in places.values():
        for trail in place['trails']:
            relation = trail.get('relation')
            if relation and len(relation_names[relation]) > 1:
                del trail['relation']
    return revision


def merge_municipal_trails(trails, additions):
    for guide in additions:
        # Preserve wiki ratings and closure flags when the wiki adds a council route.
        match = next((t for t in trails if
                      (guide.get('relation') and guide['relation'] == t.get('relation')) or
                      (normalized_code(guide['code']) == normalized_code(t['code']) and
                       normalized(guide['name']) == normalized(t['name']))), None)
        if match is None:
            trails.append({'status': 'listed', **guide})
        else:
            for key, value in guide.items():
                match.setdefault(key, value)
            if guide.get('status') == 'closed':
                match['status'] = 'closed'


def build(cache):
    cache.mkdir(parents=True,exist_ok=True)
    features = boundaries(cache)
    revision = mainland(cache,features)
    guides = json.loads((ROOT / 'scripts' / 'municipal-guides.json').read_text())
    municipal_trails = json.loads((ROOT / 'scripts' / 'municipal-trails.json').read_text())
    official_trails = json.loads((ROOT / 'scripts' / 'official-trails.json').read_text())
    guide_details = json.loads((ROOT / 'scripts' / 'trail-details.json').read_text())
    for feature in features:
        place = feature['properties']
        merge_municipal_trails(place['trails'], municipal_trails.get(place['id'], []))
        if place['id'] in guides:
            place['guide'] = guides[place['id']]
        links = official_trails.get(place['id'], {})
        details = guide_details.get(place['id'], {})
        for trail in place['trails']:
            key = f"{trail['code']} | {trail['name']}"
            if key in links:
                trail['officialUrl'] = links[key]
            if key in details:
                record = details[key]
                # Use the itinerary described by the timing source when it differs from the wiki.
                trail.update(record.get('itinerary', {}))
                trail['guideDetails'] = {k: v for k, v in record.items() if k != 'itinerary'}
    countries = json.loads(download(NE,cache/'europe.json').read_text())['features']
    land = [rounded(shape(x['geometry']).intersection(box(-19,25,5,49)).simplify(.008)) for x in countries if x['properties']['ADMIN'] in ('Spain','Morocco','France','Algeria')]
    data = dict(date=datetime.now(ZoneInfo('Europe/Lisbon')).date().isoformat(),wiki=revision,land=land,features=features)
    target=ROOT/'dist'/'atlas-data.js'
    target.with_suffix('.tmp').write_text('window.ATLAS = '+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n')
    target.with_suffix('.tmp').replace(target)
    from collections import Counter
    print(len(features),'municipalities;',Counter(t['status'] for f in features for t in f['properties']['trails']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache',type=Path,help='Reuse downloads in this directory. Use an empty directory for a fresh snapshot.')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(args.cache or Path(temp))
