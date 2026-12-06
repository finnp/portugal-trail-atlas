"""Rebuild the local map snapshot. Pass a directory for source downloads."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unicodedata
from urllib.parse import urljoin, quote
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import requests
from pyproj import Transformer
import shapely
from shapely.geometry import box, shape

ROOT = Path(__file__).resolve().parents[1]
WIKI = 'https://pt.wikipedia.org/wiki/Lista_de_percursos_pedestres_de_pequena_rota_em_Portugal'
NE = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson'
CLOSED = re.compile(r'interdit[oa]|indispon[ií]vel|intransit[aá]vel|encerrad[oa]|desativad[oa]|abandonad[oa]|descontinuad[oa]|temporariamente fechad[oa]', re.I)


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


def mainland(cache, features):
    doc = html(download(WIKI, cache / 'wiki.html'))
    revision = urljoin(WIKI,doc.select_one('#t-permalink a')['href'])
    places = {normalized(f['properties']['name']): f['properties'] for f in features}
    for heading in doc.select('.mw-parser-output h4'):
        section = heading.find_parent('section')
        if heading.get_text(strip=True).startswith('Ilha '):
            continue
        place = places[normalized(heading.get_text(strip=True))]
        place['wikiAnchor'] = heading['id']
        area_link = revision + '#' + quote(heading['id'])
        for li in section.select('li'):
            for ref in li.select('sup.reference'):
                ref.decompose()
            raw = clean(li.get_text(' ',strip=True))
            match = re.match(r'^((?:PR[C]?\s*\d+(?:[.,]\d+)?\s+)?PR[C]?\s*\d+(?:[.,]\d+)?(?:\s*[A-Z]{3}(?:(?:[-/]|\s+)[A-Z]{3}\b)*\b)?)[\s:–-]*(.+)',raw)
            if not match:
                continue
            code, rest = match.groups()
            title = re.split(r'\s*\(|\s+[–-]\s+(?=(?:PR\s|\d|Entidade|Interdit|Temporariamente|Intransit))|\s*•|\s+\d+(?:[.,]\d+)?\s*km\b',rest,flags=re.I)[0]
            title = clean(title)
            km = re.search(r'(\d+(?:[.,]\d+)?)\s*km\b', rest,re.I)
            form = re.search(r'\b(circular|linear)\b', rest,re.I)
            link = li.select_one('a.external[href^="https://"]')
            inactive = bool(CLOSED.search(rest) or li.find(['del','s','strike']))
            trail = dict(code=clean(code),name=title or clean(rest),status='closed' if inactive else 'listed',url=link['href'] if link else area_link)
            if km: trail['km'] = float(km[1].replace(',','.'))
            if form: trail['form'] = form[1].capitalize()
            # Merge duplicate citations while retaining separately listed linear and circular variants.
            duplicate = next((t for t in place['trails'] if normalized(t['code']) == normalized(code)
                              and normalized(t['name']) == normalized(trail['name'])
                              and not (t.get('form') and trail.get('form') and t['form'] != trail['form'])), None)
            if duplicate:
                if trail['url'] != area_link: duplicate['url'] = trail['url']
                for field in ('form','km'):
                    if field in trail: duplicate.setdefault(field,trail[field])
                if inactive: duplicate['status'] = 'closed'
            else:
                place['trails'].append(trail)
    return revision


def build(cache):
    cache.mkdir(parents=True,exist_ok=True)
    features = boundaries(cache)
    revision = mainland(cache,features)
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
