# Data sources

Every source used by the pipeline, with licence and the attribution string it requires.
Attribution strings are also written into each region's `manifest.json`.

| Source | Used for | Access | Licence | Attribution |
|---|---|---|---|---|
| OpenStreetMap | Roads, footpaths, building footprints, names | `api.openstreetmap.org/api/0.6/map` | ODbL 1.0 | Map data (c) OpenStreetMap contributors |
| Environment Agency LIDAR Composite DSM 1 m (last return) | Building heights, roof shapes, OSM alignment | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-last-return-dsm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency LIDAR Composite DSM 1 m (first return) | Trees: canopy height, crowns; first minus last return separates foliage from solid objects | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-first-return-dsm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency LIDAR Composite DTM 1 m | Terrain heights: mesh and Landscape heightmap | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |

Town surveys that choose regions (D33) read the same OpenStreetMap data (ODbL, same attribution) through the
Overpass API (`overpass.kumi.systems`; `overpass-api.de` answered 502 on 2026-12-07); nothing built comes from them.

## Candidates (not yet used)
- Environment Agency survey tiles (OGL v3.0), by 5 km OS tile: POST a GeoJSON polygon (WGS84) to
  `environment.data.gov.uk/tiles/collections/survey/search`; each result's `uri` downloads a zip. Over Uckfield
  (TQ41ne = TQ4515, TQ42se = TQ4520): National LIDAR Programme point cloud 2020 (one LAZ per tile, ~250-280 MB,
  flown 2020-01-20), vertical aerial photography RGB 2009 at 10 cm (ECW, ~425 MB a tile; TQ42se returned 404 on
  2026-12-07), LIDAR point cloud 2009, NLP intensity and VOM. Downloaded to `data/cache/survey/` on the owner's PC;
  reading them needs `laspy[lazrs]` (LAZ) and a GDAL with the ECW driver (#0030).
- Wikimedia Commons, Category:Highlands Inn, Uckfield (CC BY-SA; two are Geograph photos): reference photos of the
  pub's roof, looked at, not used as data.
- OS Open Zoomstack / OS OpenMap Local: building footprints cross-check (OGL).
- Copernicus GLO-30: fallback terrain outside EA coverage (reachable via public S3).
