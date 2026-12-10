"""Bundle a municipality's GPX files from a trail map routes.json manifest."""

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from build_track_index import TRACKS, atlas_trails, build as build_track_index, bundle_bounds, read_bundle, write_script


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
        key = f"{code} | {route['name']}" if route.get("name") else code
        if key in tracks:
            raise ValueError(f"Duplicate route {key}")
        track = {"parts": read_parts(args.manifest.parent / route["gpx"])}
        source = route.get("source") or route.get("original") or route.get("guide")
        if source:
            track["source"] = source
        if route.get("attribution"):
            track["attribution"] = route["attribution"]
        if route.get("note"):
            track["note"] = route["note"]
        if route.get("approximate"):
            track["approximate"] = True
        tracks[key] = track
    if not tracks:
        raise ValueError("No GPX files listed in the manifest")
    TRACKS.mkdir(exist_ok=True)
    target = TRACKS / f"{args.municipality}.js"
    records = read_bundle(target) if target.exists() else {}
    trails = atlas_trails()[args.municipality]
    for key, track in tracks.items():
        matches = [t for t in trails
                   if key in (t["code"], f"{t['code']} | {t['name']}")]
        if len(matches) != 1:
            raise ValueError(f"Expected one atlas listing for {key}; supply its exact code and name")
        trail = matches[0]
        named = f"{trail['code']} | {trail['name']}"
        legacy = records.pop(trail["code"], {})
        previous = records.get(named, legacy)
        if track.get("source") and track["source"] == previous.get("source"):
            if previous.get("attribution"):
                track.setdefault("attribution", previous["attribution"])
        records[named] = track
    bundle_bounds(records, trails, args.municipality)
    payload = json.dumps(records, separators=(",", ":"), ensure_ascii=False)
    write_script(target,
        f'(window.ATLAS_TRACKS ??= {{}})["{args.municipality}"] = {payload};\n'
    )
    build_track_index()


if __name__ == "__main__":
    main()
