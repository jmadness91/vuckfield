# Exploration: foliage, grass, a flowing river, and cars (2026-12-13)

This report explores options for four areas and sets out the decisions; nothing in it has been built. The repo facts were read on main (31b95c1). The counts come from the 11 cached `map.osm` files, each OSM id counted once and only inside the region boxes (9.21 km²); from a rough LIDAR probe; and from DfT/ONS open data. The scripts (`osm_counts.py`, `lidar_probe*.py`, `rank_models.py`) were the coordinator's scratch and are not kept; redo a count from the cached files before relying on it. Web facts were checked on 2026-12-13, each with its URL. The owner's decisions on it: D22.1, D155.1, D160.1 (issues #155-#162).

## 0. Four facts that shape every option

- **The repo is public, and so is the CI seed (D19).** Data must be open-licensed (CLAUDE.md). Anything that is not open must stay out of git and out of the seed: a git-ignored cache, with CI falling back to a generated version. D76 already works this way for textures.
- **No Nanite.** D13 keeps SM5 with Nanite off on every mesh. Nanite needs DX12 and SM6 ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-virtualized-geometry-in-unreal-engine?application_version=5.8)). So heavy assets need LODs or cards.
- **The ground is a static mesh, not a Landscape.** D12's heightmap has never been imported (#12 was closed when the owner descoped it). Landscape-only features (grass types, river carving) do not apply.
- **Everything is generated from Python (D16).** Fab assets have to be claimed by the owner with their Epic login, once per pack, because agents cannot log in. UE 5.9 shipped on 10 Dec 2026 ([forum](https://forums.unrealengine.com/t/unreal-engine-5-9-released/2880274)) and its Python API now reaches PCG. The project is on 5.8.

## 1. Foliage: trees, hedges, woods

**What we have now.**
- **Trees.** LIDAR finds 32,377 trees across the 11 regions: 29,913 broadleaf and 2,464 conifer (`build/regions/*/trees.json`). Each is an instance of one of 5 card-crown prototypes, a procedural leaf or needle spray on two-sided cards (D25), lit by the generated M_Foliage material (D26).
- **Why they look the way they do.** Species is guessed only as broadleaf versus evergreen, from how far the leaf-off pulses get through the crown (D25, #117).
- **Hedges and shrubs are not drawn.** `trees.py` ignores anything under 2.5–3 m. Woods and lawns exist only as tints on the grass texture (D92, D107.1).

**What the data can drive** (`osm_counts.py`, `lidar_probe.py`):

| Feature | Count in the 11 regions | Comment |
|---|---|---|
| `natural=tree` nodes | 139, none with species or leaf_type | Useless for species; LIDAR already finds the trees |
| `natural=tree_row` | 0 | |
| `barrier=hedge` | 96 ways, 7.6 km | Under-mapped |
| LIDAR hedge-like strips (first return 0.8–3.5 m, vegetation, elongated) | nursery-lane ≈9 km, new-town ≈15 km, harlands ≈25 km, town-centre ≈41 km | Rough probe, not validated; includes shrubs and crown skirts. LIDAR is the real hedge source |
| Woods (`natural=wood`, `landuse=forest`) | 95 areas, 197 ha; leaf_type on 1 | |
| `natural=scrub` | 15 areas, 30 ha | |
| `leisure=garden` | 0 | Private gardens are not mapped; `landuse=residential` covers 180 ha |

- **Hedges from LIDAR.** The 2020 point cloud separates low (3), medium (4) and high (5) vegetation. The cached `point_classes_2020.tif` lumps classes 2–4 together, so re-binning the cached LAZ would sharpen hedge and shrub detection.
- **No species anywhere.** Neither LIDAR nor OSM gives species. Rules by context (woods, street, garden, riverside) would have to choose them.

**Options:**

| Option | Licence | Cost | Look | Whole-town performance | Fits "generated from data" | Effort, lanes |
|---|---|---|---|---|---|---|
| **F1** Better cards: CC0 photo leaf sets for the crowns ([ambientCG LeafSet024](https://ambientcg.com/view?id=LeafSet024), photogrammetry), more prototypes by height and context, hedges and shrubs as card meshes from LIDAR + OSM | CC0, open | £0 | Clearly better; still card-like up close | As now: instanced, about 5–10 prototypes | Fully; testable in CI | 5–8 days: town (placement, a hedges module), textures (leaf sets) |
| **F2** Megascans trees, placed by Unreal at the pipeline's positions: European Beech, Hornbeam, Black Alder, Norway Maple ([forum](https://forums.unrealengine.com/t/quixel-megaplants-megaplants-english-oak/2702708)) | Fab Standard License, not open. No standalone redistribution; private sharing is allowed ([EULA](https://www.fab.com/eula), [tiers](https://dev.epicgames.com/documentation/en-us/fab/licenses-and-pricing-in-fab)) | £0: the whole library has been free again since 5 Nov 2026 ([Quixel](https://quixel.com/news/update-megascans-are-going-free-again)) | Photoreal | Unverified without Nanite (LODs, billboards?). Needs a 1-day spike | Positions stay ours; meshes are git-ignored and CI keeps cards | 4–6 days: unreal (plus town for species classes) |
| **F3** Megaplants (English Oak, Silver Birch, Scots pine, Hazel, Rowan…) with Nanite Foliage | Fab Standard; the engine feature is **Experimental** in 5.8 ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-foliage?application_version=5.8)) | £0 | Best: wind, voxel distance LODs | Needs Nanite, so SM6 and DX12, which reopens D13 and D36. Non-Nanite export is reported broken ([forum](https://forums.unrealengine.com/t/procedural-vegetation-editor-cannot-export-non-nanite-foliage/2718593)) | As F2, plus a renderer change | 10–15 days: unreal |
| **F4** SpeedTree | Commercial: Indie $19/month, Pro $899/year; the species Library is $999/year extra ([Unity](https://unity.com/products/speedtree), [tiers](https://support.unity.com/hc/en-us/articles/15723241438228-What-is-the-difference-between-SpeedTree-Indie-Pro-Library-and-Enterprise)) | ≥ $1,200/year with Library | High; LODs and wind built in | Good | A GUI authoring tool, not data-driven | 5–10 days: a new art role |
| **F5** CC0 scans: Poly Haven shrub_01–04, fern, nettle ([list](https://api.polyhaven.com/assets?type=models&categories=plants)); EZ-Tree generator (MIT, GLB export) ([GitHub](https://github.com/dgreenheck/ez-tree)) | CC0 / MIT (EZ-Tree's textures unverified) | £0 | Good shrubs, but no British trees | Scans run to millions of triangles; they must be baked down to cards | Can feed F1's prototypes | 2–4 days: textures, town |

## 2. Grass

**What we have now.** All open ground is one flattened CC0 grass texture, tinted per vertex by land cover, canopy and noise (D92, D107.1). There are no blades and no tufts.

**What the data can drive:**

| Land cover | Area |
|---|---|
| Meadow | 76 ha |
| Farmland | 62 ha |
| Grassland | 27 ha |
| Parks | 26 ha |
| Recreation grounds | 16 ha |
| Grass | 8 ha |
| Allotments | 4 ha |
| Pitches | 2.5 ha |
| Private lawns | Unmapped, but `ground.py` already classifies every vertex |

**Options:**

| Option | Status / licence | Notes | Effort, lanes |
|---|---|---|---|
| **G1** PCG runtime scatter on our terrain mesh: World Ray Hit Query against its collision, "Generate at Runtime" within a radius of the player, density from `ground.py`'s cover ([nodes](https://dev.epicgames.com/documentation/en-us/unreal-engine/procedural-content-generation-framework-node-reference-in-unreal-engine?application_version=5.8), [modes](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-pcg-generation-modes-in-unreal-engine?application_version=5.8)) | PCG is Production Ready. GPU execution is Beta, and its documented paths sample Landscapes ([GPU](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-pcg-with-gpu-processing-in-unreal-engine?application_version=5.8)). Tufts: Poly Haven grass_medium_02 is CC0 but 1M triangles raw ([link](https://polyhaven.com/a/grass_medium_02)), so it must become cards | Dense grass only near the player. In 5.8, PCG graphs authored from Python are unverified; 5.9 adds them | 4–6 days: unreal; plus 1 day textures for the density channel |
| **G2** Landscape plus Landscape Grass Type | "Only works with the Landscape Terrain Actor" ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/grass-quick-start-in-unreal-engine?application_version=5.8)) | Would throw away the shaped ground: streets on the terrain's triangles, grading (D23, D66). No | |
| **G3** Pipeline-placed clumps in instance lists, like `trees.json` | CC0 | Fine for sparse tussocks and meadow flowers. Dense grass is not workable: 5 km² at 1 clump/m² is 5M instances | 2–3 days: textures, town |
| **G4** Mesh Terrain (convert a static mesh, weight channels into PCG) | **Experimental**; needs World Partition ([docs](https://dev.epicgames.com/documentation/unreal-engine/crafting-mesh-terrain-in-unreal-engine?application_version=5.8)) | Revisit at M5's World Partition | |

## 3. The river that flows

**What we have now.**
- **The water.** It is a mesh on the terrain's own triangles, at the level the LIDAR shows. That level is pinned at seams (D43) and held down to its banks (D51), so it is never higher than a bank.
- **The material.** The water mesh is "untextured": a flat dark colour, roughness 0.03 (`meshes.py`), with no collision and no movement.
- **Flow direction is already known.** Lines drawn against the slope are reversed, and the level never rises downstream, but none of that reaches Unreal.

**What the data can drive:**

| Feature | Count | Comment |
|---|---|---|
| River Uck (`waterway=river`) | 4 ways, 3.88 km | One width tag (10 m); no riverbank area, so it is drawn as a widened line |
| Streams | 44 ways, 10.8 km | Ridgewood Stream 2.74 km, Framfield Stream 1.97 km, Shortbridge Stream 0.49 km, unnamed 5.6 km |
| Ditches and drains | 2.7 km | |
| Culverts | 15 | |
| Weirs | 0 | |
| Ponds and similar (`natural=water`) | 17 areas, 2.3 ha | |

**Options:**

| Option | Status / licence | Notes | Effort, lanes |
|---|---|---|---|
| **W1** Flow from the pipeline. `water.py` writes each vertex's flow direction (along its line, downhill) and speed (from the fitted level's fall) into vertex colour; the mesh is untextured, so COLOR_0 is free, and Interchange already brings COLOR_0 in (D92, #138). Unreal generates a Single Layer Water material in Python, as it does M_Foliage, panning two phases of a CC0 water normal map along the flow ([SLW docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/single-layer-water-shading-model-in-unreal-engine?application_version=5.8), [flowmap technique](https://masonstevenson-dev.github.io/posts/2024-05-24-Flowmaps)) | Engine feature; CC0 texture | Keeps D43 and D51 as they are. The docs do not say whether Single Layer Water works under SM5: 1-day spike in `experiment.ps1` | 4–6 days: town (flow), unreal (material), textures (normal map) |
| **W2** UE Water plugin: a River water body per OSM line, built through the Python spline API; no carving; a WaterTerrain component on our ground ([bodies](https://dev.epicgames.com/documentation/en-us/unreal-engine/water-body-actors-in-unreal-engine?application_version=5.8), [no-Landscape setup](https://forums.unrealengine.com/t/water-body-custom-behavior/2700870), [Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/WaterBodyRiverComponent?application_version=5.8)) | **Experimental** in 5.8 ([plugin index](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/PluginIndex/Water?application_version=5.8)) | Brings swimming, buoyancy and underwater effects, which a game would want. But it duplicates our levels in Unreal splines, and rivers are reported failing on Mesh Terrain ([forum](https://forums.unrealengine.com/t/cant-get-riverwaterbody-to-work-with-converted-static-mesh-to-meshterrain/2723987)) | 8–12 days: unreal, town |
| **W3** Fluid Flux 3.0 | £270.64, Fab; confirmed on 5.5–5.6 only ([listing](https://www.fab.com/listings/196c70cd-1283-4249-bf6b-c3019d1cbe11), [forum](https://forums.unrealengine.com/t/imaginaryblend-fluid-flux/2420009)) | A simulation; overkill for a slow lowland river | |

## 4. Cars: parked now, drivable later

**What we have now.** There are no cars. D15 defers traffic and people. Parked cars are set dressing and fit "realistic town first". Drivable cars are gameplay, which is #22.

**What the data can drive:**

| Source | Count | Use |
|---|---|---|
| `service=driveway` | 124 ways, 6.0 km, for 4,918 houses (2.5 %) | Driveways must be inferred: the hard standing between a house front and its street |
| `highway=service`, untagged / parking aisles | 337 ways (21.5 km) / 36 ways (2.2 km) | |
| `amenity=parking` | 64 areas, 7.3 ha (29 surface, 14 private); capacity tagged on 6, totalling 541 | About 2,100–2,900 spaces at 25–35 m² each |
| `parking:*` street tags | **0** | On-street parking has to come from rules: Highway Code rule 243, no parking within 10 m of a junction, on a bend, or across a lowered kerb or entrance ([gov.uk](https://www.gov.uk/guidance/the-highway-code/waiting-and-parking-238-to-252)) |
| Garages | 1 `building=garage`, 7 `building=garages` | |
| Census 2021 TS045, Uckfield's 4 wards ([Nomis](https://www.nomisweb.co.uk/datasets/c2021ts045)) | 6,535 households: 13.0 % no car, 39.5 % one, 34.2 % two, 13.3 % three or more; 1.48 cars or vans per household | About 9,700 cars and vans, so how many sit on each driveway |
| LIDAR 2020: solid objects 1.1–2.3 m high, 5–16 m² | nursery-lane 207 (28 ha, 373 buildings); new-town 517 (49 ha) | A Jan-2020 snapshot that cannot tell a car from a shed, wall or dense hedge; at most a hint of where hard standing is |

**Driving.**
- **Chaos Vehicles can be set up in Blueprint alone** ([how-to](https://dev.epicgames.com/documentation/en-us/unreal-engine/how-to-set-up-vehicles-in-unreal-engine)): a WheeledVehiclePawn, wheel Blueprints, and a skeletal mesh with one bone per wheel. Its source sits under `Experimental/`, and the docs carry no status label ([API](https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/ChaosVehicles)).
- **Python reaches the movement component** ([Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/ChaosWheeledVehicleMovementComponent)) but apparently not the Animation Blueprint's Wheel Controller node. So all cars would share one Animation Blueprint copied from Epic's Vehicle template ([template](https://dev.epicgames.com/documentation/en-us/unreal-engine/vehicle-template-in-unreal-engine)).
- **Parked cars should be different assets:** cheap static LOD meshes, instanced, with colour per instance. The player's car is swapped to the drivable actor on entry.

**Asset options.** No realistic car with an interior is CC0. Poly Haven's only car sits under a dust sheet ([covered_car](https://polyhaven.com/a/covered_car)).

| Option | Licence | Price | Interiors, RHD | Fit, effort |
|---|---|---|---|---|
| **C1** Epic City Sample Vehicles: 13 drivable, generic types (sedan, coupe, SUV, hatchback, sports car, pickup, taxi, van, bus…) ([Fab](https://www.fab.com/listings/2909157b-ddfa-4cef-a925-69dc2467021f)) | "UE-Only Content – Licensed for Use Only with Unreal Engine-based Products" | Free | The detailed mesh is swapped in only after a crash ([forum](https://forums.unrealengine.com/t/how-to-add-steering-wheel-rotation-to-chaos-vehicle-which-is-set-up-based-on-city-sample/2710816)). They look American and left-hand drive; the side is not verified. City Sample is reported broken in 5.7 ([forum](https://forums.unrealengine.com/t/ue-5-7-city-sample-broken/2701997)) | Best free way to prototype driving: 3–5 days, unreal |
| **C2** Fictional realistic packs on Fab: Leartes sedan £15.45 ([Fab](https://www.fab.com/listings/3813fd53-e8e1-4730-8941-be33cf26714a)); Nytefox sedans £57.98 each, Chaos-ready, animated steering wheel ([Fab](https://www.fab.com/listings/08659c6b-2a0e-407a-b866-8bf849d21b16)); Luxury Vehicles £77, 74–89k triangles ([Fab](https://www.fab.com/listings/18c5df9d-6930-4842-8218-c8d95681c98b)) | Fab Standard, not open | £15–80 a car | Interiors yes; no right-hand-drive version found | Realistic, no trademark issue; 2–4 days a model to fit and RHD |
| **C3** Real-brand replicas: SQUIR €129 a new model ([site](https://squir.com/)); TurboSquid, CGTrader, Hum3D at about $129–199+; render-grade 400k–2M triangles | TurboSquid "Editorial": "Using these models in video games is considered a commercial use and is prohibited" without the brand's permission ([help](https://www.turbosquid.com/help/en/articles/9937424-editorial-use-information)). Ford-licensed models need Ford's approval for each use ([help](https://www.turbosquid.com/help/en/articles/9937458-ford-license-restrictions)) | $1,300–2,000 for 10 | Interiors yes; right-hand drive rare; retopology needed | Licence blocks game use |
| **C4** CC BY replicas on Sketchfab: Honda e with a detailed interior, 2.2M triangles ([link](https://sketchfab.com/3d-models/free-honda-e-detailed-interior-2021-814cf3f8cfd64594b1c4f96e873c3cef)); Austin Mini 1968, 956k triangles, rough interior ([link](https://sketchfab.com/3d-models/austin-mini-mini-cooper-1968-34651008e7074c03ab3aa7e1795dbd00)) | CC BY 4.0, open with attribution, but "trademark rights are not licensed" (§2(b)(2), [legal code](https://creativecommons.org/licenses/by/4.0/legalcode.en)) | Free | Few models; heavy | Hero cars only |
| **C5** Generate generic cars: Cargen Blender add-on, 14 body types with full interiors ([Superhive](https://superhivemarket.com/products/cargen-car-generator-for-blender)) | Add-on $21 personal / $42 commercial; licence of the generated cars unstated | $42 | Interiors yes; RHD unverified | Fits "generated", but Blender is only a preview tool today (D71) |

**Trademarks**, briefly and not as legal advice:
- **US case law.** Activision beat AM General's Humvee claim in 2020 under the US Rogers test ([THR](https://www.hollywoodreporter.com/thr-esq/call-duty-wins-first-amendment-victory-use-humvees-1287882)). The Supreme Court narrowed that test in 2023 ([Bloomberg Law](https://news.bloomberglaw.com/ip-law/jack-daniels-high-court-win-leaves-trademark-rogers-test-hazy)).
- **Outcomes differ by country** ([IBA](https://www.ibanet.org/ip-july-2021-3d-object-video-games-ip)).
- **What games do.** Racing games license each car; GTA and BeamNG use fictional brands ([article](https://racinggames.gg/article/the-real-reason-racing-games-ditch-licensed-cars-for-fictional-brands)). No UK-specific source was found.

**UK specifics.**
- **Fleet, top 10 models** (UK, licensed cars, 2026 Q2, ranked by `rank_models.py` from DfT [df_VEH0120_UK](https://assets.publishing.service.gov.uk/media/6aad4b12086ce7c57b8186f3/df_VEH0120_UK.csv), OGL v3.0, [index](https://www.gov.uk/government/statistical-data-sets/vehicle-licensing-statistics-data-files)): 1 Ford Fiesta 1.26M; 2 VW Golf 0.95M; 3 Vauxhall Corsa 0.91M; 4 Ford Focus 0.86M; 5 Nissan Qashqai 0.70M; 6 VW Polo 0.69M; 7 Toyota Yaris 0.59M; 8 Vauxhall Astra 0.53M; 9 Mini 0.52M; 10 BMW 3 Series 0.47M.
- **These ten are only 21.5 % of cars.** Next come the Audi A3, Kia Sportage, BMW 1 Series, Fiat 500 and Nissan Juke. In practice the fleet is about 8 shapes: superminis, small family hatches, compact SUVs, city cars, executive saloons and estates, and vans.
- **Vans are common.** Wealden has 103,659 cars and 17,559 vans ([VEH0105](https://assets.publishing.service.gov.uk/media/6aad561bce3f006bd4346ce1/veh0105.ods)).
- **The local fleet is old.** 49 % of Wealden's cars were first registered in 2015 or earlier, against 41 % for the UK ([VEH9901](https://assets.publishing.service.gov.uk/media/6aad56203f8e4e96a6a66a39/veh9901.ods)), so older body shapes matter.
- **No open data gives make or model by area.** No open table has colour either. DVLA figures via RAC (2020) give black 20 %, silver 18 %, blue 17 %, grey 15 %, white 13.5 %, red 10.7 % ([RAC](https://media.rac.co.uk/pressreleases/white-cars-continue-to-enjoy-surge-in-popularity-but-black-remains-most-common-3026128)).
- **Plates.** Front plates are black on white, rear plates black on yellow, to BS AU 145e ([gov.uk](https://www.gov.uk/displaying-number-plates/rules-number-plates)). The format is AB12 CDE, and Brighton's memory tags GP–GY suit Uckfield. I and Q never appear in the three random letters ([Wikipedia](https://en.wikipedia.org/wiki/Vehicle_registration_plates_of_the_United_Kingdom)), so putting one in guarantees a plate is fictional.
- **Right-hand drive.** None of the sources sells game-ready UK RHD interiors. Converting is a rebuild of the dashboard, not a mirror ([forum](https://forum.reallusion.com/PrintTopic366820.aspx)).

## 5. Recommended path: a small first slice per area

1. **Water first.** W1 on the River Uck, seen from town-centre's existing `bridge` viewpoint (High Street). It is cheap, open-licensed, uses data we already compute, and is the most visible "alive" change. Start with the 1-day Single Layer Water and SM5 spike.
2. **Foliage.** F1 in nursery-lane: CC0 photo leaves on the crowns, and hedges from OSM plus LIDAR strips. Separately, a 1-day F2 spike puts 3 free Megascans trees beside our cards in an experiment level, at SM5 with no Nanite, measuring frame time. That spike happens only if the owner allows Fab assets.
3. **Grass.** G1 in one park, for example West Park (`leisure=park`, 26 ha), on runtime generation within about 60 m of the player, with CC0 tufts baked into cards. Decide whether to move to 5.9 first, since its Python API reaches PCG.
4. **Cars.** Placement first, independent of assets. A pipeline `cars.json`, built like `trees.json`, gives position, heading, size class and colour: driveways from census rates, kerbside by rule 243, car parks by area. First slice: one street and one car park, using about 4 City Sample body types as stand-ins. Asset choice and driving wait for the owner's decisions.
5. **Lanes.**
   - town: flow, hedges, car placement.
   - textures: leaf sets, the water normal map, grass density.
   - unreal: materials, PCG, the car import.
   - A fifth `vehicles` lane only once #22 makes cars playable; it would add load on the one Unreal check.

## 6. Decisions only the owner can make

1. **Licence rule for art assets.**
   - (a) Keep CC0/CC BY only. This means F1, W1, G1 with CC0 tufts, and no realistic cars.
   - (b) Also allow free but non-open assets (Fab Standard, Epic UE-only), never committed and never seeded, with a CI fallback. This unlocks Megascans and City Sample.
   - (c) Also allow paid assets.
2. **Budget.** £0, about £100–500 (5–8 fictional cars, or Cargen), or £1,000+ a year (SpeedTree with Library, or branded replicas).
3. **Real brands or realistic generic cars.** Branded models' licences forbid game use without the maker's permission. Recommended: generic UK-looking cars shaped on the top-10 fleet.
4. **Drivable cars are gameplay, which means deciding #22 and revisiting D15.** Parked cars do not need that decision.
5. **Renderer.** Accepting SM6 and Nanite (revisiting D13 and D36) is needed for Nanite Foliage and Megaplants, both still Experimental.
6. **Fab claims.** The owner claims Fab assets with their Epic account.

## 7. Risks

- **Experimental features may break between versions.** Nanite Foliage, the Water plugin, Mesh Terrain and PCG on the GPU are all Experimental or Beta. UE 5.9 has just shipped.
- **Licence leakage.** In a public repo, a non-open asset that is committed or seeded once is a licence breach. Every such asset doubles the paths to test, because CI must use the fallback.
- **Performance without Nanite.** It depends on LODs. Wind animation on many instances keeps invalidating virtual shadow-map pages ([Epic blog](https://www.unrealengine.com/tech-blog/virtual-shadow-maps-in-fortnite-battle-royale-chapter-4?lang=en-US), [invalidation modes](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/EShadowCacheInvalidationBehavior)). About 9,700 parked cars need instancing and cheap LODs.
- **Python-only generation (D16).** The vehicle Animation Blueprint, and PCG graphs in 5.8, may need one copied template asset.
- **Data gaps.** OSM has no species, few driveways and no parking tags; the LIDAR is from 2020. Inferred placements will be wrong in places, and the owner will see it.
- **The check bottleneck.** Every visual slice needs cameras and an Unreal check. Four areas at once would swamp the single check slot.
