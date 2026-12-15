# Data sources

Every source used by the pipeline, with licence and the attribution string it requires.
Attribution strings are also written into each region's `manifest.json`.

| Source | Used for | Access | Licence | Attribution |
|---|---|---|---|---|
| OpenStreetMap | Roads, footpaths, building footprints, names; land cover (woods, scrub, meadows, farmland) tinting the ground (ground batch, `ground.py`) | `api.openstreetmap.org/api/0.6/map` | ODbL 1.0 | Map data (c) OpenStreetMap contributors |
| Environment Agency LIDAR Composite DSM 1 m (last return) | Building heights, roof shapes, OSM alignment | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-last-return-dsm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency LIDAR Composite DSM 1 m (first return) | Trees: canopy height, crowns; first minus last return separates foliage from solid objects; the canopy under which the ground is woodland floor or shaded (ground batch, `ground.py`) | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-first-return-dsm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency LIDAR Composite DTM 1 m | Terrain heights: mesh and Landscape heightmap; resampled by the same WCS (`SCALEFACTOR`, 25-400 m) for the coarse ground up to 15 km round the world (#17, `surround.py`) | WCS `environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs` | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency Vertical Aerial Photography RGB 2009, 10 cm (flown 2009-01-23) | Roof materials from roof colour (D35) | Survey tiles: POST a GeoJSON polygon (WGS84, `application/geo+json`) to `environment.data.gov.uk/tiles/collections/survey/search`, GET the result's `uri` (a zip of 1 km ECWs per 5 km OS tile; TQ4515 425 MB, TQ4520 313 MB). `pipeline/tools/aerial_photos.py` (QGIS's GDAL reads ECW) crops each region to `data/cache/<region>/aerial_rgb_2009.tif` (25 cm JPEG GeoTIFF + coverage mask), carried in the CI seed. The flight covers New Town and the south of the town centre only: roofs decided by it new-town 410 / 600 buildings, town-centre 265 / 1979, nursery-lane 8 / 373, harlands 5 / 928 | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| Environment Agency National LIDAR Programme point cloud 2020 (flown 2020-01-20, classified, ~2.2-2.5 points/m^2) | Building outlines checked against its building class; the ones it shows wrong redrawn from it (D44, #18); 2020 shells told from flat roofs by the scaffold the laser saw through on their decks (D59.1); hedges and shrubs drawn from its vegetation classes (D158.2, #158) | Survey tiles (as above; product `national_lidar_programme_point_cloud`, one LAZ per 5 km tile, TQ4515 248 MB, TQ4520 284 MB). `pipeline/tools/point_classes.py` (`laspy[lazrs]`) bins each region's points into `data/cache/<region>/point_classes_2020.tif` (0.5 m, points per cell: building 6; ground and low/medium vegetation 2-4; high vegetation 5; unclassified 1; 0.7-3.8 MB a region) and `point_tops_2020.tif` (0.5 m, uint16: the highest return of a pulse with more than one return, cm above the region's DTM; 0.3-5.1 MB a region) and `veg_tops_2020.tif` (0.5 m, uint16: the highest return classed as vegetation, 3-5, cm above the region's DTM; 0.4-5.3 MB a region), carried in the CI seed | OGL v3.0 | Contains Environment Agency information (c) Environment Agency and database right |
| The Traffic Signs Regulations and General Directions 2016 (SI 2016/362), and the Traffic Signs Manual, chapters 3 (2019) and 5 (2018), DfT | Road markings' dimensions and where they go (#127 step 4, `markings.py`): centre lines (diagram 1008), give-way lines (1003A); pinned on #127, 2026-12-13 | [legislation.gov.uk](https://www.legislation.gov.uk/uksi/2016/362/pdfs/uksi_20160362_en.pdf), [TSM ch. 5](https://assets.publishing.service.gov.uk/media/5c4ace6ded915d38a0611abc/traffic-signs-manual-chapter-05.pdf), TSM ch. 3 on gov.uk | OGL v3.0 | Contains public sector information licensed under the Open Government Licence v3.0 |
| ONS Census 2021, TS045 "Car or van availability", Uckfield's four wards (6,535 households) | Parked cars: how many cars each household has (#157, D157.1, `cars.HOUSEHOLD_CARS`) | [Nomis](https://www.nomisweb.co.uk/datasets/c2021ts045) | OGL v3.0 | Source: Office for National Statistics, licensed under the Open Government Licence v3.0 |
| DfT vehicle licensing statistics: VEH0120 (licensed cars by make and model, UK) and VEH0105 (licensed vehicles by body type and local authority) | Parked cars: the fleet's eight body shapes and the share of vans (#157, #160, D160.1, `cars.BODIES`) | [df_VEH0120_UK](https://assets.publishing.service.gov.uk/media/6aad4b12086ce7c57b8186f3/df_VEH0120_UK.csv), [VEH0105](https://assets.publishing.service.gov.uk/media/6aad561bce3f006bd4346ce1/veh0105.ods), [index](https://www.gov.uk/government/statistical-data-sets/vehicle-licensing-statistics-data-files) | OGL v3.0 | Contains public sector information licensed under the Open Government Licence v3.0 |
| Car colours: six shares (black 20 %, silver 18, blue 17, grey 15, white 13.5, red 10.7) from DVLA figures, as the RAC reported them (2020). No open table publishes colour (research 2026-12-13, section 4) | Parked cars' colours (#157, `cars.PALETTE`) | [RAC press release](https://media.rac.co.uk/pressreleases/white-cars-continue-to-enjoy-surge-in-popularity-but-black-remains-most-common-3026128) | Facts only (six percentages); no text or image is used | Car colour shares: DVLA figures reported by the RAC (2020) |
| The Highway Code, rules 238-252 (waiting and parking; rule 243: where not to park), DfT | Where kerbside cars may stand (#157, D157.1, `cars.kerbs`) | [gov.uk](https://www.gov.uk/guidance/the-highway-code/waiting-and-parking-238-to-252) | OGL v3.0 | Contains public sector information licensed under the Open Government Licence v3.0 |

## Photographic textures (D76)
CC0 1.0 texture sets: no attribution required; listed anyway. Each is fetched by `pipeline/tools/fetch_textures.py`
(`python -I`) into its own directory `data/cache/textures/<set>/`, only its pinned maps kept (sha256 in
`pipeline/vuckfield/photos.py`), 2K JPG, never committed; the build resynthesises 1K tiles from them (photos.py).
Licences checked 2026-12-08: ambientCG "All ambientCG assets are provided under the Creative Commons CC0 1.0
Universal License" (docs.ambientcg.com/license); Poly Haven "Our assets are all licensed as CC0" (polyhaven.com/license).

| Set (cache directory) | Library, asset, author | Used for | Licence |
|---|---|---|---|
| `ambientcg-Bricks085` | ambientCG, [Bricks085](https://ambientcg.com/view?id=Bricks085) (photogrammetry, 2.4 x 1.2 m) | Red brick walls, facades, doors; the ground storey under tile-hanging and weatherboarding | CC0 1.0 |
| `ambientcg-Bricks105` | ambientCG, [Bricks105](https://ambientcg.com/view?id=Bricks105) (photogrammetry, 2.4 x 1.2 m) | Buff brick walls | CC0 1.0 |
| `ambientcg-PaintedPlaster017` | ambientCG, [PaintedPlaster017](https://ambientcg.com/view?id=PaintedPlaster017) (photogrammetry) | White and cream render (tinted) | CC0 1.0 |
| `ambientcg-WoodSiding009` | ambientCG, [WoodSiding009](https://ambientcg.com/view?id=WoodSiding009) (photogrammetry) | Weatherboarding (tinted white) | CC0 1.0 |
| `polyhaven-roof_3` | Poly Haven, [Roof 3](https://polyhaven.com/a/roof_3), Rob Tuytel (2 x 2 m) | Tile-hanging (plain clay tiles) | CC0 1.0 |
| `polyhaven-ceramic_roof_01` | Poly Haven, [Ceramic Roof 01](https://polyhaven.com/a/ceramic_roof_01), Rob Tuytel (3.5 x 3.5 m) | Clay roofs: plain tiles, courses below its ridge row (#95) | CC0 1.0 |
| `polyhaven-roof_slates_03` | Poly Haven, [Roof Slates 03](https://polyhaven.com/a/roof_slates_03), Rob Tuytel (3 x 3 m) | Slate roofs (#95) | CC0 1.0 |
| `polyhaven-bitumen` | Poly Haven, [Bitumen](https://polyhaven.com/a/bitumen), Rob Tuytel (20 x 20 m) | Felt: flat roofs, and low slopes of small buildings (#95) | CC0 1.0 |
| `ambientcg-CorrugatedSteel005` | ambientCG, [CorrugatedSteel005](https://ambientcg.com/view?id=CorrugatedSteel005) (procedural) | Profiled sheet, painted goosewing grey: low slopes of buildings over 200 m^2 (#95) | CC0 1.0 |
| `ambientcg-Grass004` | ambientCG, [Grass004](https://ambientcg.com/view?id=Grass004) (procedural, Substance: not a photograph; no CC0 photograph of a green lawn in either library, 2026-12-09) (1.4 x 1.4 m) | All open ground, tinted per vertex by OSM land cover (ground batch) | CC0 1.0 |
| `ambientcg-Asphalt015` | ambientCG, [Asphalt015](https://ambientcg.com/view?id=Asphalt015) (photogrammetry; size unpublished, drawn 2 x 2 m) | Carriageways and platform tops: tarmac, worn per vertex (#127) | CC0 1.0 |
| `ambientcg-Asphalt031` | ambientCG, [Asphalt031](https://ambientcg.com/view?id=Asphalt031) (photogrammetry; size unpublished, drawn 1 x 1 m) | Footways and footbridge decks: a finer asphalt, worn per vertex (#127 step 2) | CC0 1.0 |
| `polyhaven-concrete_pavement_02` | Poly Haven, [Concrete Pavement 02](https://polyhaven.com/a/concrete_pavement_02), Charlotte Baglioni (1.8 x 1.8 m, drawn 2.7 m: 450 mm flags) | Concrete flags: shopping streets, footways tagged paved, front steps' treads (#127 step 2) | CC0 1.0 |
| `polyhaven-gravel_ground_01` | Poly Haven, [Gravel Ground 01](https://polyhaven.com/a/gravel_ground_01), Rob Tuytel (3 x 3 m) | Unsealed paths: tagged unsealed, and untagged paths in the country (#127 step 2) | CC0 1.0 |
| `ambientcg-PavingStones118` | ambientCG, [PavingStones118](https://ambientcg.com/view?id=PavingStones118) (photogrammetry, 1.75 x 1.75 m: clay pavers 175 x 58 mm a pitch, herringbone) | Houses' drives (`M_drive`, #172) | CC0 1.0 |
| `ambientcg-LeafSet024` | ambientCG, [LeafSet024](https://ambientcg.com/view?id=LeafSet024) (photographed leaves on an opacity map; 9 beech leaves on a 40 cm atlas; Color and Opacity only) | Broadleaf crowns' cards: single leaves cut out and laid at true size on twigs, in clumps of sprays, by `textures._spray` (#158, D158.1) | CC0 1.0 |
| `ambientcg-LeafSet019` | ambientCG, [LeafSet019](https://ambientcg.com/view?id=LeafSet019) (photographed sprays on an opacity map; 3 cypress sprays, Leyland or Lawson's; Color and Opacity only) | Conifer crowns' cards: sprays cut out and laid along branchlets by `textures._branch` (#158) | CC0 1.0 |

Ridge and hip caps (#95) are drawn by `textures._ridge` (half-round tiles, mortar joints and bedding), no set; so is
the kerb (#127 step 2) by `textures._kerb` (precast units, joints, arris, a darker foot).

Town surveys that choose regions (D33) read the same OpenStreetMap data (ODbL, same attribution) through the
Overpass API (`overpass.kumi.systems`; `overpass-api.de` answered 502 on 2026-12-07), or the core API `/map` per box
when Overpass is down (ringles-cross, 2026-12-07); landmark positions are looked up with Nominatim
(`nominatim.openstreetmap.org`, the same OSM data). Nothing built comes from them.

## Non-open art assets (D155.1)
Free assets licensed for Unreal use only (Fab Standard License, Epic's UE-only content), allowed for art since
2026-12-13; data stays open. Each is claimed by the owner on Fab, added only to the unreal lane's project under a
git-ignored folder that check.py proves untracked (#155), never committed and never in the CI seed, and whatever
uses it has an open fallback. Engine content a material of ours samples is listed too (the first row). No Fab pack
added yet; the last two rows are planned.

The columns, one row per Fab listing:
- **Asset:** the listing's title as Fab shows it, linked to the listing.
- **Pack folder:** each top folder the claim made under `unreal/Content/`, read after "Add to project" with
  `git status --short --ignored unreal/Content` (`!!` lines). Every such folder is git-ignored, whatever its name
  (D155.2); a pack never goes under `Content/Python/` or `Content/Vuckfield/`.
- **Used for:** the issue and what loads it, then its open fallback: what CI and the other worktrees draw without it.
- **Licence:** as the listing names it (Fab Standard License; UE-Only Content), and the engine versions it lists.
- **Claimed:** who claimed it on Fab (the owner's Epic account; agents cannot log in), the date, and the engine
  version picked at "Add to project".

| Asset (Fab listing) | Pack folder under `unreal/Content/` | Used for (open fallback) | Licence | Claimed |
|---|---|---|---|---|
| Engine content: `water_n` (`/Engine/Functions/Engine_MaterialFunctions02/ExampleContent/Textures/water_n`) | none: it ships with the engine, never copied into the project | #156: M_Water's default `NormalTexture` (`vuckfield_ue/water.py`, `STAND_IN_NORMAL`), on every flowing water until water.glb carries textures' open `T_water_N`, which replaces it with no code change (fallback: `T_water_N`; until it exists, `Strength` 0, a flat surface) | Unreal Engine EULA (engine content, UE only) | none: installed with UE 5.8 |
| [City Sample Vehicles](https://www.fab.com/listings/2909157b-ddfa-4cef-a925-69dc2467021f) | not yet (likely `Vehicle/`) | #160's driving prototype (fallback: a box car) | UE-Only Content; lists UE 5.0-5.3 | not yet |
| 3 Megascans trees (#161: e.g. European Beech, Hornbeam, Black Alder) | not yet (likely `Fab/`) | #161's spike beside our cards (fallback: our cards) | Fab Standard License | not yet |

## Candidates (not yet used)
- Environment Agency survey tiles (OGL v3.0), by 5 km OS tile: POST a GeoJSON polygon (WGS84) to
  `environment.data.gov.uk/tiles/collections/survey/search`; each result's `uri` downloads a zip. Over Uckfield
  (TQ41ne = TQ4515, TQ42se = TQ4520): National LIDAR Programme point cloud 2020 (now used, above), vertical aerial
  photography RGB 2009 at 10 cm (now used, above; TQ42se 404'd on the morning of
  2026-12-07 and downloaded that afternoon), LIDAR point cloud 2009, NLP intensity and VOM. Downloaded to
  `data/cache/survey/` on the owner's PC; reading them needs `laspy[lazrs]` (LAZ) and a GDAL with the ECW driver
  (#30). The survey search lists no other aerial photography over Uckfield (2026-12-07).
- Wikimedia Commons, Category:Highlands Inn, Uckfield (CC BY-SA; two are Geograph photos): reference photos of the
  pub's roof, looked at, not used as data.
- OS Open Zoomstack / OS OpenMap Local: building footprints cross-check (OGL).
- Copernicus GLO-30: fallback terrain outside EA coverage (reachable via public S3).
