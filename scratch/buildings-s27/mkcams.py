"""Write world-builder/cameras/183-roofs-read-where-they-stand.json: each view's look point 0.75 of the way from the
eye to the building's centre at 5 m (so the sight test meets no wall of its own short of it), Maltmead's as #153's.

usage: python -I mkcams.py <out.json>
"""
import json
import sys

E = 0.75


def cam(cid, frm, centre, note, h=5.0, eye=1.7):
    fe, fn = frm
    ce, cn = centre
    look = (fe + E * (ce - fe), fn + E * (cn - fn), eye + E * (h - eye))
    return {"id": cid, "from": f"{fe:.1f},{fn:.1f},{eye:g}", "look": f"{look[0]:.1f},{look[1]:.1f},{look[2]:.1f}",
            "note": note}


cams = [
    {"id": "maltmead-cottage-east", "from": "547375.9,121115.8,1.7", "look": "547363.9,121116.2,2.5",
     "note": "town-centre 676049742, Maltmead Cottage, its east end (#153's view 08): on main a lean-to over the whole "
             "cottage and a flat wing at 4.19 m over its south half, a flat-topped wall with the neighbour's cream "
             "gable over it; now a plain gable (eave 2.57 m, ridge 4.6 m), read 2.6 m south-west of its outline"},
    cam("hunters-way-24-27", (546965.5, 121729.4), (546951.3, 121743.5),
        "town-centre 460995817 and 460995820, 27 and 24 Hunters Way: on main 27 (middle) a gable with flat wings round "
        "it and 24 (left) a steep lean-to; now plain gables (rms against the LIDAR 0.54 -> 0.18 m and 0.55 -> 0.30)"),
    cam("hadley-house", (547485.8, 121694.6), (547466.6, 121700.1),
        "town-centre 580932568, Hadley House, 139 High Street, from the east: on main a hipped tower over a low flat "
        "wing; now one hipped roof at full height"),
    cam("frenchs-fancy-dress", (547293.1, 121354.2), (547302.6, 121371.8),
        "town-centre 432450005, French's Fancy Dress (retail), one of the 5 roofs D183.1 fits worse (rms 0.34 -> "
        "0.53 m): read 2.7 m south with its row, its roof becomes four wings with low eaves, and its front's two "
        "shopfronts become a door (a front too low for a shopfront). Watch it"),
    cam("cambridge-way-26", (547450.4, 122216.2), (547442.1, 122234.5),
        "ringles-cross 461011513, 26 Cambridge Way, its gable end from the street: on main a gable with a lean-to wing "
        "on its right; now one wide gable over three windows (rms 0.51 -> 0.31 m)"),
    cam("streele-view-5", (548016.3, 121812.3), (548002.6, 121815.2),
        "hempstead 435859242, 5 Streele View, its gable end: on main the ridge stood off-centre, one slope longer; now "
        "a symmetric gable (rms 0.56 -> 0.16 m)"),
    cam("birch-close-13", (548038.2, 121742.0), (548054.8, 121753.2),
        "hempstead 438332802, 13 Birch Close, the end of the row: on main a front gable stood across its roof; now its "
        "roof runs on with the row's (rms 0.75 -> 0.21 m)"),
    cam("rocks-park-road-77", (546838.3, 121188.1), (546848.7, 121172.2),
        "west-park 431574992, 77 Rocks Park Road: on main a shallow lean-to and wings; now a plain gable (rms 0.39 -> "
        "0.18 m)"),
    cam("hunters-way-15", (546884.6, 121629.5), (546864.9, 121636.7),
        "west-park 460995830, 15 Hunters Way (pink): on main a hipped pyramid over a low block; now a two-storey block "
        "under one hipped roof"),
    cam("budletts-barn", (547990.0, 123380.0), (548013.5, 123401.7),
        "budletts 618008919 (a barn, building=yes), from 15 m over the yard: unchanged (before = after). Without the "
        "reach's cover guard it read 3 m into the conifers behind it, a steep gable 4 m over its neighbours", h=4.0,
        eye=15.0),
]
out = {"issue": 183, "lane": "buildings",
       "what": "#183 (D183.1): a roof whose 1 m search finds its building only in part, on that search's edge, is read "
               "up to 3 m off its outline where it finds it whole; 80 roofs change in 9 regions, nearly all a flat "
               "wing or a lean-to round a higher wing becoming one plain gable or hip (Maltmead Cottage, #153's view "
               "08); one shop loses its shopfronts (frenchs-fancy-dress)",
       "cameras": cams}
with open(sys.argv[1], "w", newline="\n") as f:
    f.write(json.dumps(out, indent=1) + "\n")
