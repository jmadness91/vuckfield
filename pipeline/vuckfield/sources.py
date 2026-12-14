"""Downloads from public data sources, cached per region.

- OpenStreetMap API v0.6 `map` call (ODbL). Overpass is the usual choice but
  is unreliable from some networks; the core API is enough for small regions.
- Environment Agency LIDAR Composite DTM 1m via WCS (Open Government Licence).
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests

from .region import Region

USER_AGENT = "vuckfield-pipeline/0.1 (+https://github.com/jmadness91/vuckfield)"
OSM_MAP_URL = "https://api.openstreetmap.org/api/0.6/map"
EA_WCS_URL = "https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs"
EA_DTM_COVERAGE = "13787b9a-26a4-4775-8523-806d13af58fc__Lidar_Composite_Elevation_DTM_1m"
# Last-return surface model: rooftops, with less tree canopy than first-return. Used for building heights.
EA_DSM_URL = "https://environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-last-return-dsm-1m/wcs"
EA_DSM_COVERAGE = "9ba4d5ac-d596-445a-9056-dae3ddec0178__Lidar_Composite_Elevation_LZ_DSM_1m"
# First-return surface model: the top of the canopy (last return sees into trees, mostly flown leaf-off).
EA_DSM_FIRST_URL = "https://environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-first-return-dsm-1m/wcs"
EA_DSM_FIRST_COVERAGE = "df4e3ec3-315e-48aa-aaaf-b5ae74d7b2bb__Lidar_Composite_Elevation_FZ_DSM_1m"

# Fetch a little beyond the region so roads and terrain don't stop short at the edge.
OSM_MARGIN_M = 50.0
# LIDAR: the Landscape heightmap rounds the region up to whole components, overhanging by up to one
# 63-quad section (62 m); heightmap.export refuses to invent terrain past the downloaded raster.
# Older caches may have a 10 m margin; they still work where the overhang is small, otherwise --refresh.
DTM_MARGIN_M = 64.0


# The files a region's build reads from data/cache/<region>/ (what the CI seed must contain).
CACHE_FILES = ("map.osm", "dtm_1m.tif", "dsm_lz_1m.tif", "dsm_fz_1m.tif")
# The EA's 2009 aerial photos cropped to the region (tools/aerial_photos.py, D35): never downloaded by the build,
# which uses it where present (roof materials) and falls back where the flight did not reach. In the CI seed when
# made.
AERIAL_FILE = "aerial_rgb_2009.tif"
# The EA's 2020 point cloud binned to 0.5 m cells by class (tools/point_classes.py, D44): building outlines are
# checked against it (outlines.py). Like the photo crop: never downloaded by the build, in the CI seed when made.
POINT_CLASSES_FILE = "point_classes_2020.tif"
# And per 0.5 m cell, the highest return of a pulse that came back more than once (see-through: scaffolding, rails,
# branches), in cm above the DTM (tools/point_classes.py, #59): a 2020 shell's deck is told from a flat roof by it.
POINT_TOPS_FILE = "point_tops_2020.tif"
# And per 0.5 m cell, the highest return classed as vegetation (3, 4, 5), in cm above the DTM (tools/point_classes.py,
# #158): hedges and shrubs are drawn from it (hedges.py).
VEG_TOPS_FILE = "veg_tops_2020.tif"
OPTIONAL_CACHE_FILES = (AERIAL_FILE, POINT_CLASSES_FILE, POINT_TOPS_FILE, VEG_TOPS_FILE)
RETRY_STATUS = {429, 500, 502, 503, 504}
RETRIES = 6
MAX_WAIT_S = 120.0


def _wait_s(resp: requests.Response | None, attempt: int) -> float:
    """Honour Retry-After (seconds) when given; otherwise back off 5, 10, 20, ... seconds."""
    after = resp.headers.get("Retry-After") if resp is not None else None
    if after and after.strip().isdigit():
        return min(float(after), MAX_WAIT_S)
    return min(5.0 * 2 ** attempt, MAX_WAIT_S)


def _download(url: str, params: list[tuple[str, str]] | dict, dest: Path, timeout: int = 120,
              sleep=time.sleep) -> Path:
    """GET to a file, retrying rate limits (429) and server errors with backoff: the EA service throttles
    shared IPs such as CI runners, and a throttled first request should not fail a whole build.
    VUCKFIELD_OFFLINE=1 (CI) refuses to download at all: the seeded cache must already hold everything."""
    if os.environ.get("VUCKFIELD_OFFLINE") == "1":
        raise RuntimeError(f"{dest} is not in the source-data cache and VUCKFIELD_OFFLINE=1; refresh the CI seed "
                           f"from a machine that has it: python tools/publish_source_data.py")
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(RETRIES):
        try:
            resp = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == RETRIES - 1:
                raise
            sleep(_wait_s(None, attempt))
            continue
        if resp.status_code in RETRY_STATUS and attempt < RETRIES - 1:
            sleep(_wait_s(resp, attempt))
            continue
        break
    resp.raise_for_status()
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(resp.content)
    tmp.replace(dest)
    return dest


def fetch_osm(region: Region, refresh: bool = False) -> Path:
    dest = region.cache_dir / "map.osm"
    if dest.exists() and not refresh:
        return dest
    min_lon, min_lat, max_lon, max_lat = region.bbox_lonlat(OSM_MARGIN_M)
    bbox = f"{min_lon:.6f},{min_lat:.6f},{max_lon:.6f},{max_lat:.6f}"
    return _download(OSM_MAP_URL, {"bbox": bbox}, dest)


def _fetch_ea(region: Region, url: str, coverage: str, dest: Path, refresh: bool) -> Path:
    if dest.exists() and not refresh:
        return dest
    m = DTM_MARGIN_M
    params = [
        ("service", "WCS"),
        ("version", "2.0.1"),
        ("request", "GetCoverage"),
        ("CoverageId", coverage),
        ("format", "image/tiff"),
        ("subset", f"E({region.min_e - m:.0f},{region.max_e + m:.0f})"),
        ("subset", f"N({region.min_n - m:.0f},{region.max_n + m:.0f})"),
    ]
    return _download(url, params, dest)


def fetch_dtm(region: Region, refresh: bool = False) -> Path:
    return _fetch_ea(region, EA_WCS_URL, EA_DTM_COVERAGE, region.cache_dir / "dtm_1m.tif", refresh)


def fetch_dsm(region: Region, refresh: bool = False) -> Path:
    return _fetch_ea(region, EA_DSM_URL, EA_DSM_COVERAGE, region.cache_dir / "dsm_lz_1m.tif", refresh)


def fetch_dsm_first(region: Region, refresh: bool = False) -> Path:
    return _fetch_ea(region, EA_DSM_FIRST_URL, EA_DSM_FIRST_COVERAGE, region.cache_dir / "dsm_fz_1m.tif", refresh)
