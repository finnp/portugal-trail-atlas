# Trilhos

An interactive atlas of the numbered PR and PRC walking routes listed on Portuguese Wikipedia for mainland Portugal. Open `dist/index.html` in a browser. All map data, fonts and application assets are bundled locally.

## Data

The 278 municipal polygons are drawn from DGT’s CAOP 2025. Each municipality shows the PR routes under its Wikipedia heading. “Active” means the entry has no recorded closure. The directory cannot confirm current trail conditions. Shared entries count once in the mainland total and once in each municipality that lists them.

Trail listings are adapted from [Portuguese Wikipedia](https://pt.wikipedia.org/wiki/Lista_de_percursos_pedestres_de_pequena_rota_em_Portugal) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The atlas links the specific revision in its data dialog. Boundaries are simplified from the [Direção-Geral do Território](https://www.dgterritorio.gov.pt/cartografia/cartografia-tematica/caop). Surrounding coastlines come from [Natural Earth](https://www.naturalearthdata.com/). Shaded relief uses [Mapzen terrain tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).

## Refresh the snapshot

Use Python 3.11 or newer. From this folder, run the following in a virtual environment.

```sh
python -m pip install -r scripts/requirements.txt
python scripts/build_atlas.py
```

The importer downloads the current article and the pinned CAOP edition. Passing `--cache DIRECTORY` reuses existing downloads for development. The optional `python scripts/build_relief.py` command regenerates the bundled terrain image.
