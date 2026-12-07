"""Bundle a municipality's GPX files from a trail map routes.json manifest."""

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def read_parts(path):
    root = ET.parse(path).getroot()
    parts = []
    for tag, point_tag in [("trk/trkseg", "trkpt"), ("rte", "rtept")]:
        for segment in root.findall("./" + "/".join("{*}" + name for name in tag.split("/"))):
            points = [
                [round(float(point.attrib[key]), 6) for key in ("lat", "lon")]
                for point in segment.findall("{*}" + point_tag)
            ]
            if len(points) >= 2:
                parts.append(points)
    if not parts:
        raise ValueError(f"No GPX track or route in {path}")
    return parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("municipality", help="Four-digit CAOP municipality code")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    if not (len(args.municipality) == 4 and args.municipality.isdigit()):
        parser.error("Expected a four-digit municipality code")
    tracks = {}
    for route in json.loads(args.manifest.read_text()):
        if not route.get("gpx"):
            continue
        code = route["code"]
        if code in tracks:
            raise ValueError(f"Duplicate route code {code}")
        track = {"parts": read_parts(args.manifest.parent / route["gpx"])}
        if route.get("source"):
            track["source"] = route["source"]
        if route.get("note"):
            track["note"] = route["note"]
        if route.get("approximate"):
            track["approximate"] = True
        tracks[code] = track
    if not tracks:
        raise ValueError("No GPX files listed in the manifest")
    folder = Path(__file__).resolve().parents[1] / "dist" / "tracks"
    folder.mkdir(exist_ok=True)
    payload = json.dumps(tracks, separators=(",", ":"), ensure_ascii=False)
    (folder / f"{args.municipality}.js").write_text(
        f'(window.ATLAS_TRACKS ??= {{}})["{args.municipality}"] = {payload};\n'
    )


if __name__ == "__main__":
    main()
