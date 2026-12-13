"""Avalanche Canada ATES zones from the trip-planner KMZs.

The KMZs are Avalanche Canada's and are never committed. Point ATES_DATA (or
--data) at a folder holding index.json and the KMZs it lists, such as
ski-conditions/data/ates.
"""
from __future__ import annotations

import json
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

ZONE_CLASS = {"#zone_green_style": 1, "#zone_blue_style": 2, "#zone_black_style": 3}

# Region boxes as (min_lat, min_lon, max_lat, max_lon), the same as
# ski-conditions' config.Regions.
REGIONS = {
    "sea-to-sky": (49.30, -123.60, 50.60, -122.40),
    "rockies": (50.70, -117.10, 52.00, -115.50),
}


# Avalanche Canada has no ATES areas inside the Rockies box: Parks Canada
# maps the national parks itself. The nearest labelled terrain is the east
# side of the Columbia Mountains around Golden, used as the stand-in test
# region until there are Rockies labels.
EAST_COLUMBIAS = (50.30, -117.60, 52.60, -115.00)


def region_of(lat: float, lon: float) -> str:
    """Report group: sea-to-sky, rockies, east-columbias or elsewhere."""
    for name, (s, w, n, e) in [*REGIONS.items(), ("east-columbias", EAST_COLUMBIAS)]:
        if s <= lat <= n and w <= lon <= e:
            return name
    return "elsewhere"


Ring = list[tuple[float, float]]  # (lon, lat)


@dataclass
class Area:
    id: int
    name: str
    region: str
    outline: list[list[Ring]] = field(default_factory=list)  # polygons: [outer, *holes]
    zones: list[tuple[int, list[Ring]]] = field(default_factory=list)

    def bounds(self) -> tuple[float, float, float, float]:
        """(min_lon, min_lat, max_lon, max_lat) of the outline, or the zones without one."""
        rings = [p[0] for p in self.outline] or [z[1][0] for z in self.zones]
        lons = [x for r in rings for x, _ in r]
        lats = [y for r in rings for _, y in r]
        return min(lons), min(lats), max(lons), max(lats)


def _ring(text: str) -> Ring:
    out = []
    for tok in text.split():
        parts = tok.split(",")
        if len(parts) >= 2:
            out.append((float(parts[0]), float(parts[1])))
    return out


def _polygons(pm, ns) -> list[list[Ring]]:
    out = []
    for poly in pm.iter(ns + "Polygon"):
        outer = poly.find(f"{ns}outerBoundaryIs/{ns}LinearRing/{ns}coordinates")
        holes = poly.findall(f"{ns}innerBoundaryIs/{ns}LinearRing/{ns}coordinates")
        if outer is not None and outer.text:
            out.append([_ring(outer.text)] + [_ring(h.text) for h in holes if h.text])
    return out


def read_kmz(path: Path, area_id: int, name: str = "", region: str = "") -> Area:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".kml"))))
    ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
    area = Area(id=area_id, name=name or (root.findtext(f"{ns}Document/{ns}name") or "").strip(), region=region)
    for pm in root.iter(ns + "Placemark"):
        style = pm.findtext(ns + "styleUrl")
        if style == "#area_styles":
            area.outline += _polygons(pm, ns)
        elif style in ZONE_CLASS:
            for p in _polygons(pm, ns):
                area.zones.append((ZONE_CLASS[style], p))
    if not region and (area.outline or area.zones):
        w, s, e, n = area.bounds()
        area.region = region_of((s + n) / 2, (w + e) / 2)
    return area


def load_areas(data: Path) -> list[Area]:
    """Every area in data/index.json that has at least one zone."""
    index = json.loads((data / "index.json").read_text())
    areas = []
    for entry in index:
        lat, lon = entry["centre"]
        a = read_kmz(data / entry["file"], entry["id"], entry.get("name", ""), region_of(lat, lon))
        if a.zones:
            areas.append(a)
    return areas
