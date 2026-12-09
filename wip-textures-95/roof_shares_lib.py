import shapely
from shapely.geometry import Polygon

from vuckfield import roofs


def faces_of(w, roof, ox, oy):
    local = Polygon([(x - ox, y - oy) for x, y in w.polygon().exterior.coords],
                    [[(x - ox, y - oy) for x, y in r.coords] for r in w.polygon().interiors]).buffer(0)
    raw = local
    local = shapely.set_precision(local, roofs.GRID_M)
    if roof.wings:
        wings = [roofs.Wing(x.frame.shifted(-ox, -oy), x.shape, x.eave, x.rise) for x in roof.wings]
    else:
        wings = [roofs.Wing(roofs.Frame.of(local), roof.shape, roof.eave, roof.rise)]
    return roofs._roof_faces(local if len(wings) == 1 else raw, wings, roof.ground), wings
