# Trilhos

An interactive atlas of the PR and PRC walking routes listed on the OpenStreetMap Wiki for mainland Portugal. Open `dist/index.html` in a browser. All map data, fonts and application assets are bundled locally.

## Data

The 278 municipal polygons are drawn from DGT’s CAOP 2025. Each municipality shows the PR routes under its mainland OSM Wiki heading. “Active” means the wiki does not identify a former, abandoned, closed or otherwise unavailable route. The numbered foot symbols indicate mapping completeness. The directory cannot confirm current trail conditions. Shared entries count once in the mainland total and once in each municipality that lists them.

Trail listings are adapted from [OpenStreetMap Wiki contributors](https://wiki.openstreetmap.org/wiki/Portugal/Percursos_Pedestres) under [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). The atlas links the specific revision in its data dialog. Boundaries are simplified from the [Direção-Geral do Território](https://www.dgterritorio.gov.pt/cartografia/cartografia-tematica/caop). Surrounding coastlines come from [Natural Earth](https://www.naturalearthdata.com/). Shaded relief uses [Mapzen terrain tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).

The municipality detail panel links to verified council, tourism or local park guides where available. The URLs are keyed by CAOP municipality code in `scripts/municipal-guides.json` and travel with the offline snapshot.

Trail names link to official route descriptions or published trail leaflets where available. The OSM button opens the trail’s OpenStreetMap relation. The importer matches links in `scripts/official-trails.json` by municipality, route code and trail name so variants can have their own destinations.

## Refresh the snapshot

Use Python 3.11 or newer. From this folder, run the following in a virtual environment.

```sh
python -m pip install -r scripts/requirements.txt
python scripts/build_atlas.py
```

The importer downloads the current article and the pinned CAOP edition. Passing `--cache DIRECTORY` reuses existing downloads for development. The optional `python scripts/build_relief.py` command regenerates the bundled terrain image.
