"""The procedural footway's and path's means (VUCKFIELD_PHOTOS=0), with textures._mean_to and with it the identity:
how tight a test of the means can be, and whether it tells the two apart.

usage: python -I ci_mean127.py   (run from pipeline/)"""
import os

os.environ["VUCKFIELD_PHOTOS"] = "0"
import numpy as np  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

for label in ("as is", "identity"):
    if label == "identity":
        textures._mean_to = lambda a, mean: a
    textures.clear_caches()
    for n, want in (("footway", photos.FOOTWAY_MEAN), ("path", photos.PATH_MEAN)):
        got = np.asarray(textures.image(n), float).reshape(-1, 3).mean(axis=0)
        print(label, n, got.round(3), "off", np.abs(got - want).max().round(3))
