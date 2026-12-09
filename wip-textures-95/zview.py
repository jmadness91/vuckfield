"""z-buffer views (tools/render_view.py's rasteriser, mean texture colours) from experiment.ps1-style cameras:
python -I zview.py <out dir> <region>[,<region>...] "id=x,y,z,pitch,yaw" ... (world cm; yaw 0 east, 90 south)."""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "C:/source/vuckfield-textures/pipeline/tools")
import render_view  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rids = sys.argv[2].split(",")
for cam in sys.argv[3:]:
    name, vals = cam.split("=")
    x, y, z, pitch, yaw = (float(v) for v in vals.split(","))
    eye = np.array([x / 100 + 547400, 120750 - y / 100, z / 100])
    p, w = math.radians(pitch), math.radians(yaw)
    d = np.array([math.cos(w) * math.cos(p), -math.sin(w) * math.cos(p), math.sin(p)])
    tris, cols = zip(*(render_view.region_triangles(r, eye[:2], 250.0) for r in rids))
    img = render_view.render(np.concatenate(tris), np.concatenate(cols), eye, eye + 50 * d, (960, 540), 60.0)
    Image.fromarray(img).save(out / f"{name}.png")
    print(out / f"{name}.png")
