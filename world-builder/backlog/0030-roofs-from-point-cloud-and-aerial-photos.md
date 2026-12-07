---
id: 30
title: Finer roofs from the EA point cloud and 10 cm aerial photos
state: open
labels: [type:feature, area:pipeline, area:data, priority:p3]
milestone: M1
created: 2026-12-07
closed:
github:
---
## Problem
Roofs are fitted to the 1 m last-return DSM (D27). At 1 m a wing narrower than ~3 m cannot be placed, so dormers,
porches, chimneys and small cross gables are not modelled, and edge pixels blur roof into ground. Roof materials
(clay, slate, felt) are picked at random per building, not seen.

## Evidence
The Environment Agency publishes, openly (OGL v3.0), for both Uckfield tiles (TQ41ne, TQ42se): the National LIDAR
Programme point cloud 2020 (LAZ, every return with its classification) and vertical aerial photography RGB 2009 at
10 cm (ECW). Both downloaded to `data/cache/survey/` on 2026-12-07 (see sources.md, Candidates). Not usable yet:
reading LAZ needs `laspy[lazrs]` in the pipeline venv (installing it was blocked by a permission prompt, owner to
approve); ECW needs a GDAL built with the ECW driver (e.g. QGIS / OSGeo4W), which pip cannot provide. The aerial
tile TQ42se (New Town, town centre) returned 404 on 2026-12-07.

## Done when
The roof fit reads building-class points from the point cloud (denser and unblurred) instead of the raster DSM,
with the same tests passing; and, if the photos can be read, each roof's material comes from its colour in the
aerial photo. Sources attributed in sources.md.

## Progress (2026-12-07)
Owner approved the installs: `laspy[lazrs]` is in the pipeline venv; QGIS LTR is installed (winget OSGeo.QGIS_LTR),
whose GDAL reads ECW. The point cloud is 2.2 points/m^2 (1.65 first returns/m^2; 1.46 on The Highlands' roof)
against the 1 m DSM's 1/m^2: no finer roof detail, but it is classified (building / vegetation / ground), which
could drop tree samples over roofs and trim outlines drawn too big (#18). The aerial photos are the next use.
