"""Photographic CC0 texture sets (D76): where each comes from and the maps it gives.

`tools/fetch_textures.py` downloads each set into its own directory, data/cache/textures/<set id>/ (shared,
never committed, D17). Each map is pinned by its sha256, so a build either reads exactly these pixels or, when a
set is absent (CI, a fresh checkout), leaves its materials procedural (textures.py). A map present but not as
pinned is an error, never a silent fallback. Downloads are untrusted: the fetch tool keeps only the pinned maps.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from .region import CACHE_DIR

TEXTURES_DIR = CACHE_DIR / "textures"
ROLES = ("color", "normal", "roughness", "ao")  # normal: OpenGL convention (+Y up), as glTF expects
LEAF_ROLES = ("color", "opacity")  # a leaf set (#158): the photographed leaves and their cut-out, all the cards use


@dataclass(frozen=True)
class PhotoSet:
    id: str                 # its directory under data/cache/textures
    source: str             # "ambientcg" | "polyhaven"
    asset: str              # the library's own id
    page: str               # where a person can see it and its licence
    licence: str
    download: str | tuple[str, ...]  # a zip of maps (ambientCG), or one URL per role (Poly Haven)
    files: tuple[tuple[str, str, str], ...]  # (role, file name in the set's directory, sha256)

    def path(self, role: str) -> Path:
        return TEXTURES_DIR / self.id / dict((r, f) for r, f, _ in self.files)[role]

    def has(self, role: str) -> bool:
        return any(r == role for r, _, _ in self.files)

    def present(self) -> bool:
        return all((TEXTURES_DIR / self.id / f).exists() for _, f, _ in self.files)

    def label(self) -> str:
        return f"{self.source}:{self.asset}"


def _acg(asset: str, pins: dict[str, str], ao: bool = True, roles: tuple[str, ...] = ROLES) -> PhotoSet:
    """ao: the set ships an ambient occlusion map (not all do; without one, occlusion is 1). roles: the maps kept
    (a leaf set's, LEAF_ROLES: its colour and its cut-out)."""
    names = {"color": "Color", "normal": "NormalGL", "roughness": "Roughness", "ao": "AmbientOcclusion",
             "opacity": "Opacity"}
    return PhotoSet(f"ambientcg-{asset}", "ambientcg", asset, f"https://ambientcg.com/view?id={asset}", "CC0 1.0",
                    f"https://ambientcg.com/get?file={asset}_2K-JPG.zip",
                    tuple((r, f"{asset}_2K-JPG_{names[r]}.jpg", pins.get(r, "")) for r in roles if ao or r != "ao"))


def _ph(asset: str, pins: dict[str, str]) -> PhotoSet:
    names = {"color": "diff", "normal": "nor_gl", "roughness": "rough", "ao": "ao"}
    files = tuple((r, f"{asset}_{names[r]}_2k.jpg", pins.get(r, "")) for r in ROLES)
    return PhotoSet(f"polyhaven-{asset}", "polyhaven", asset, f"https://polyhaven.com/a/{asset}", "CC0 1.0",
                    tuple(f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/{asset}/{f}" for _, f, _ in files),
                    files)


SETS: dict[str, PhotoSet] = {s.id: s for s in (
    # Red-brown facing brick, stretcher bond (ambientCG: 2.4 x 1.2 m).
    _acg("Bricks085", {"color": "b309bab11b16d75e067b532f2fa0b2a46f376f55fbcbd6940689f43d1960cd5e",
                       "normal": "45ba710ee2a5cc0de9dd5e5a9b1241b77ca790022c15fb3e193ed27416d3e72f",
                       "roughness": "0930068ad9f8a85d790b504e0946498827fc2087957cae70fd1d2b9d4d5d0307",
                       "ao": "55ded87a6bae3143fc2b483a7dcfe3cac2adba0e860dc14df60f645d760e6d38"}),
    # Buff stock brick (2.4 x 1.2 m).
    _acg("Bricks105", {"color": "5012466e278ae7972aa59ae1b0dc7cfe2c40c476ecc66da8db8d79ac473ee8ba",
                       "normal": "c3e23095bbc22a2d418559ac480863ef819d42fb1670b591ebf90d1b1f238cee",
                       "roughness": "5541c9c6de96f9639432f086996d3e26ebfbf8aa2db6117d755844d55b186797",
                       "ao": "0fe4e6148ba2bc80bdcaf9c8b99d2e30c163ee69305908bdacb00ded7870685f"}),
    # White painted render.
    _acg("PaintedPlaster017", {"color": "1690e0a8839a1db6ac7e339929ddfad885b5c34145ea206f2aa03d7669f73f44",
                               "normal": "8cacf9983fedd60bf28faa231d841ada117298ed4daa8675d3bf771069144470",
                               "roughness": "c22b06fa7c7ad48fd1218575899627a68d0340af1133330881bc04587689179e"},
         ao=False),
    # Painted overlapping boards: weatherboarding.
    _acg("WoodSiding009", {"color": "a54c4735df8cf6effc0cc2b85dab50f1d228493cc98090970bbb8d11b4844bc3",
                           "normal": "d1dc5fb165bc915a5345f70b64339f5378b19ef9558198ee1e9cdde5f9519984",
                           "roughness": "983c17c21a05e95c0127e6ba02bab4a70d25d6578535452356eac3ef07cf8c69"},
         ao=False),
    # Plain clay tiles, weathered (Poly Haven: 2 x 2 m): tile-hanging.
    _ph("roof_3", {"color": "421c31130dd10820c057833dadcadcb1d048d788ba2ed1f22f42a9e02df265c3",
                   "normal": "e6b3e971d7164427c8be45be35493cbfcbf838c44d9441a6aa8d169e0a862764",
                   "roughness": "c7243054082081e48922ba2e4bb7ac8b46469f6a0c8f6951dba79c57fbeb74b0",
                   "ao": "d76c4106bc78a0fbd0044900bb69600aeff7479f4c4bd6ef99c0db3541552a6d"}),
    # Roofs (#95, batch 3). Plain clay tiles, weathered, mossy (Poly Haven: 3.5 x 3.5 m; its top row is a ridge).
    _ph("ceramic_roof_01", {"color": "c379cae4c7443b5d0b47a351e8b8ede8bf70ed986b7fbad8ac92ef3717605609",
                            "normal": "6be43ec2513045a1bf20073e1be5d77bad6d58bbb6e7d95de4facee24328c620",
                            "roughness": "6701a1c67dbc4639961449f861278ae378627f0c2a052bdbf0b185250b436c4e",
                            "ao": "a01539eec3ef2d20e2a88f9c559c63a4cfd8869a0d3fb10ccf1bd600a570b5a3"}),
    # Natural slate, even courses (3 x 3 m; its top rows are a ridge).
    _ph("roof_slates_03", {"color": "955eb467fc609e4509c2354f0b88755ffa137dac352b651efed95026f4a6aa5c",
                           "normal": "f797ad9756e6584736831cf07f79872440a6a4811c80f9bcedd3b20b05c7596d",
                           "roughness": "bd583b73aa9c496f0d8012c2d6acaa704d6acce912d7de1d5af723bbeffa9942",
                           "ao": "bb9fead7c988e5ae9df406a7daa3bb6a2e10156dd41fa1f954a52d50ea15a426"}),
    # Bitumen roofing felt in rolls, their laps across (20 x 20 m): flat roofs.
    _ph("bitumen", {"color": "709bf2bd8753197f90c0ea1fc3a735c1e06ffd7cb4aabdb9bd9401f9df607e31",
                    "normal": "9b7c1c1f5d1b99eadc652b4b1553305cff3285f4621aab23de3dff7357b7ecb6",
                    "roughness": "0e1ad6b7542b826ae084d373eec033db9578368d3769ce51101e275230516e78",
                    "ao": "ccd0e7517b4d7966badbb666a788ec7fbdb92bde4b2df37a4c98187b63a3452f"}),
    # Ground (ground batch). Short dense lawn grass (ambientCG: 1.4 x 1.4 m). Made procedurally (Substance), not
    # photographed: neither library has a CC0 photograph of a green lawn (Poly Haven's grass sets are brown, autumn).
    _acg("Grass004", {"color": "735b141c8f1972e70a45879424f1238fea9f887324173097785f4ac36e67e9a3",
                      "normal": "15ccad231764049d6581a52076d02bb6b627df77895cb0508e4017d8a4877fef",
                      "roughness": "c449fdf1e779eb7be5a19c1d58ee28cc155ed0523a141b151f3cbc843c4ae2e3",
                      "ao": "0f9180993db4c7b9479ad2a4b65763d90e8668fb7e800baff68cac1883a9dff5"}),
    # Corrugated steel sheet, its profile in the normal map (ambientCG: ten ribs across): low roofs of big buildings.
    _acg("CorrugatedSteel005", {"color": "02712624718790be0d84d8ec3ed7cdf5240a94f46d1fac670a62c6cb6f66bb0f",
                                "normal": "bd785f2c7be529e23d4afff642614819c02f023e0c8481abb243bf795c5e6c91",
                                "roughness": "4beef4bbb697d6bab7c7b8c1460ab056576b58b0025fc4be10cba4ba7167faa7",
                                "ao": "b1f83d8a70b62ccec632677ab55c84f95cda902b0f70175423e5c0336504153e"}),
    # Roads (#127). Asphalt with its chippings, weathered grey, photographed (ambientCG publishes no size: at 2 m
    # its chippings are 8-18 mm, a UK road's). No occlusion map.
    _acg("Asphalt015", {"color": "bcfeaf0b66a5659019c28c98ca814ea7dda430749406f254069f0c0599b5b4bb",
                        "normal": "99d987030c63b39c72c0742f6daf9b950faa5f0e78da97ae97ee005d18ce38f4",
                        "roughness": "04ec3c23cac1fb79e1fa3782441b88ec727cb20879e19b7ebc060a761870dfa7"},
         ao=False),
    # Footways (#127 step 2). A finer asphalt, light grey, photographed (ambientCG publishes no size: at 1 m its
    # chippings are 3-7 mm, a footway's 6 mm macadam).
    _acg("Asphalt031", {"color": "ec3f0f9e82f851ef93611d1215aefa77b486b87e04d1fc3897a1eadb6305dcfa",
                        "normal": "26f2295ef43517b66475f5ec525578ae1bf73a541b78671a1e912168bd13a144",
                        "roughness": "7514d94c7dbadf8d81f9b795f536adedaabb6fd0e25d5a24f9e03d77e2424078",
                        "ao": "a042e21745e71699ee695b211a798ba5a46436e9d813b5f2e6c70775305799ec"}),
    # Concrete flags, 6 x 6 of them, each its own tone (Poly Haven: 1.8 x 1.8 m, so 300 mm flags as photographed).
    _ph("concrete_pavement_02", {"color": "a634f169ef1bb928585340f7feac69375b2bbbdfc0448e316dbaebe03bd5bf89",
                                 "normal": "5bd05a222f82cceb6001847dcdf3b75b623ddb38b9cd00acbf4663299553c366",
                                 "roughness": "788dcdd015bafdf8759b83294628dc6cce464a5d38bc98e8f4458373941f8bc7",
                                 "ao": "b7e90bb77056bb4ffbe1b082b49862068d6a062f607e24585ed249d3ca92e598"}),
    # Compacted gravel and earth with dirt in patches: an unsealed path (3 x 3 m).
    _ph("gravel_ground_01", {"color": "b626c16301208b67eba976ad71860d98fd6fe82ae1c87d9d27692e70c1089cd2",
                             "normal": "571eb16b158eb8581ab5348579a26f42c3c711536941f347074795e79afe6329",
                             "roughness": "18d0214f0b5b916d2439a24eef32ac82574f3fc34d1bef02fc92abfbf3d69fce",
                             "ao": "3b105ca28c6d8bc7821bd61eb1535dac1b98f1deb18e119370b83bee7f871c37"}),
    # Drives (#172). Red clay pavers in a 90-degree herringbone, weathered, moss in the joints (ambientCG: 1.75 x 1.75 m,
    # so its pavers lie 175 x 58 mm a pitch).
    _acg("PavingStones118", {"color": "1500d9841f174b8171d5af3d8fb5bf2f2162044df17733a66985c9f8f4f11996",
                             "normal": "124c567cf8b0dfd52b9ef836c02425106cb49f902b786dfc4c76f95ce7aeb6f2",
                             "roughness": "43351a10f2ef97c27d37fb1f6e5897b99c055525ea34b97adbae570c7667a1c5",
                             "ao": "6da8fd3373c56a9e1bd6a365ac945051d646bc452f5f1295d1175189fe35a3fd"}),
    # Foliage (#158): leaves photographed flat on white, each cut out by its opacity map. Nine beech leaves on a
    # 40 cm atlas (the broadleaf cards' sprays are laid from them, textures.py) and three cypress sprays, Leyland or
    # Lawson's, the evergreen of the gardens (the conifer cards').
    _acg("LeafSet024", {"color": "da791cef092ad05f1409e41b5cfd83fc7cfc068ffc656ef775f1b94e2d9f166d",
                        "opacity": "9b473ec80076da82e1969e3bb898f5fb18643c8c2f9afcddae6f4750b9f098b7"},
         roles=LEAF_ROLES),
    _acg("LeafSet019", {"color": "fb710279acab55ffc135014857ca24369e63c6224871608def297bd93c392fad",
                        "opacity": "1ced7951d7efae9894855f4d551c125ffcf469d14838ed0f31790992b9843f7f"},
         roles=LEAF_ROLES),
)}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def available(set_id: str) -> bool:
    """Whether the set's maps are all in the cache, checked against their pins (an error if one differs).
    VUCKFIELD_PHOTOS=0 says no for every set: the build as CI makes it, without the sets."""
    s = SETS[set_id]
    if os.environ.get("VUCKFIELD_PHOTOS", "1") == "0":
        return False
    if not s.present():
        if (TEXTURES_DIR / s.id).exists():  # half a set would mix photographic and procedural walls of one kind
            raise RuntimeError(f"{TEXTURES_DIR / s.id} lacks some of its maps; re-fetch with "
                               "`python -I tools/fetch_textures.py`, or delete the directory")
        return False
    for role, name, pin in s.files:
        got = _sha256(TEXTURES_DIR / s.id / name)
        if got != pin:
            raise RuntimeError(f"{s.id}/{name}: sha256 {got} is not the pinned {pin or '(none)'}; re-fetch with "
                               "`python -I tools/fetch_textures.py` or update the pin in photos.py deliberately")
    return True


@lru_cache(maxsize=None)
def load(set_id: str, role: str) -> np.ndarray:
    """A map as float32 in [0, 1]: RGB for color and normal, one channel for roughness and ao."""
    if not available(set_id):
        raise FileNotFoundError(f"texture set {set_id} is not in {TEXTURES_DIR}")
    with Image.open(SETS[set_id].path(role)) as im:
        im = im.convert("RGB" if role in ("color", "normal") else "L")
        return np.asarray(im, dtype=np.float32) / 255.0


# --- wall tiles ----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Kind:
    """How a wall kind is made from its set. courses: rows of units (brick courses, boards, tile courses) in the set's
    image height, which tiles with exactly that many; None for a surface without courses (render), drawn at the set's
    own scale (size_m, the image's extent as published). course_m: the course drawn (UK brick 75 mm with its joint).
    joints: a course is cut at perpend joints (dark in the AO map), so the tile's seam falls in a joint; otherwise
    (boards, render) the seam is crossfaded. colour: the base colour's mean pulled to this sRGB (None: as photographed).
    roughness: the roughness map's mean pulled to this. ao: how much of the set's occlusion to keep (roof_3's is
    deep: a roof's tile gaps, too dark on a wall lit from the side)."""
    set_id: str
    courses: int | None
    course_m: float | None
    size_m: tuple[float, float]
    colour: tuple[int, int, int] | None
    roughness: float
    joints: bool
    ao: float = 1.0
    laps: float = 0.0  # boards: how much darker the shadow under each lap is drawn (the photograph's is faint)
    lap_m: float = 0.006  # and how far down it reaches (a board's lap; a clay tile's is deeper)
    paint: float = 0.0  # how much of the colour is the target's own hue (1: painted, the photograph's light and shade
                        # only; its grain's tints, yellow-green in WoodSiding009 and roof_3's lichen, go)
    mortar: tuple[int, int, int] | None = None  # bricks and mortar pulled apart: colour for the bricks, this for the
                                                # mortar (told apart by saturation), so neither tints the other
    span: tuple[float, float] | None = None  # roofs (#95): the share of the photograph's height whose courses are
    # used, each found where it is (_found_joints), not assumed even: a roof photograph has a ridge band at its top
    # and does not tile up and down. `courses` is then about how many the whole image holds.
    stretch: float = 1.0  # units drawn this much wider than photographed (a roof photo's tiles are taller than ours)
    flatten_m: float = 0.0  # ground: variation wider than about twice this is taken out of every map, so the tile
    # has no blotch that the eye, from the air, would see repeat; the ground's larger variation is its vertex colours'


# The grass texture's mean colour (sRGB): in each channel at least every land cover's tint, dried and brightened by the
# noise (textures.COVERS, ground.py; test_ground checks it), so a vertex colour of at most 1 reaches each. Its red is
# the woods' floor's (#107; it was 111, which held leaf litter to a dark olive); every other tint's vertex colour is
# lower for it and draws the same colour.
GRASS_MEAN = (148, 118, 66)
# The tarmac texture's mean (sRGB, #127): an aged UK asphalt's grey, the lightest its wear (ground.tarmac_colours, which
# can only darken) leaves a road.
TARMAC_MEAN = (84, 84, 83)
# The paved surfaces' means (sRGB, #127 step 2): a footway's asphalt, weathered a little lighter than the road's (no
# traffic, finer aggregate), the lightest its wear leaves it (ground.footway_colours); concrete flags; an unsealed
# path's earth and gravel.
FOOTWAY_MEAN = (92, 92, 90)
PAVING_MEAN = (150, 146, 138)
PATH_MEAN = (126, 110, 84)
# A drive's pavers (sRGB, #172): a weathered red clay, about as light as the footway beside it. The photograph's own
# mean (PavingStones118's colour map: 150, 115, 96 in linear light, where Kind.colour pulls it) drew the drives pale
# salmon in sun, lighter than the pavement and the brick houses behind them (Blender pairs); the procedural drive is
# drawn at it too, so a build without the set draws its colour.
DRIVE_MEAN = (126, 80, 64)

KINDS = {
    # Bricks a warm red-orange like Uckfield's stock brick, the photograph's wide lime joints a little darker (its
    # bricks average (139, 96, 79), a greyed brown-red, and its joints, 32 % of the wall, read pale pink from afar).
    "brick_red": Kind("ambientcg-Bricks085", 14, 0.075, (2.4, 1.2), (152, 70, 46), 0.85, True,
                      mortar=(150, 143, 130)),
    "brick_buff": Kind("ambientcg-Bricks105", 16, 0.075, (2.4, 1.2), (194, 164, 116), 0.85, True),
    "render": Kind("ambientcg-PaintedPlaster017", None, None, (2.4, 1.2), (226, 224, 216), 0.9, False),
    "render_cream": Kind("ambientcg-PaintedPlaster017", None, None, (2.4, 1.2), (226, 212, 178), 0.9, False),
    # Long boards: the photograph's one vertical joint is cut out and the rest stretched over the bay (D76 review:
    # its joint, repeated in every board, read as short planks).
    "weatherboard": Kind("ambientcg-WoodSiding009", 8, 0.15, (2.4, 1.2), (226, 224, 214), 0.75, False, laps=0.45,
                         paint=1.0),
    # 22 courses a storey (123 mm gauge): twice the photograph's 11, so the storey's seam joins two courses that
    # are neighbours in the photograph (25 at 110 mm left a step there no crossfade hides: tiles are not mortar).
    # #84: a brighter orange-red clay than roof_3's weathered brown, most of its lichen's green taken to the clay's
    # hue, its occlusion lighter and a shadow under each course, so the courses read at 10-20 m, not brown noise.
    "tile_hung": Kind("polyhaven-roof_3", 11, 2.7 / 22, (2.0, 2.0), (182, 98, 66), 0.8, True, ao=0.25, laps=0.35,
                      lap_m=0.012, paint=0.6),
    # Roofs (#95). Plain clay tiles at a 110 mm gauge, weathered red-brown (darker than the brick walls under them;
    # 150, 84, 62 read salmon in sun in Blender), most of the moss's tint taken to the clay's; the courses below the
    # photograph's ridge row and above its dark bottom edge. Its tiles are taller than wide (a UK plain tile shows
    # 165 x 100 mm): drawn 1.4 times as wide (Blender pairs: wider tiles, nothing smeared at 20 m).
    "roof_clay": Kind("polyhaven-ceramic_roof_01", 12, 0.11, (3.5, 3.5), (134, 68, 50), 0.75, True, ao=0.6,
                      paint=0.6, span=(0.1, 0.99), stretch=1.4),
    # Slate at a 200 mm gauge (a Welsh 500 x 250 mm slate's is 212), dark blue-grey (86, 88, 94 at roughness 0.6 read
    # silver in sun, lighter than the sheet).
    "roof_slate": Kind("polyhaven-roof_slates_03", 29, 0.2, (3.0, 3.0), (72, 75, 82), 0.72, True, ao=0.8, paint=0.3,
                       span=(0.05, 0.99)),
    # Felt, weathered dark grey, and profiled sheet painted goosewing grey (#95: low roofs of big buildings), each at
    # the photograph's own scale; the sheet's ribs (its profile is in the normal map alone) run down the slope.
    "roof_felt": Kind("polyhaven-bitumen", None, None, (20.0, 20.0), (64, 64, 66), 0.9, False),
    "roof_metal": Kind("ambientcg-CorrugatedSteel005", None, None, (2.5, 2.5), (146, 151, 150), 0.5, False, paint=1.0),
    # Ground (ground batch): every open ground's grass, at the set's own 1.4 m, its mean GRASS_MEAN (an olive no
    # ground shows: the vertex colours, which can only darken, take it to each land cover's, ground.py), flattened;
    # a third of its occlusion (all of it, mean 0.81, darkened every shaded ground a fifth: a wood's floor near black)
    "grass": Kind("ambientcg-Grass004", None, None, (1.4, 1.4), GRASS_MEAN, 0.92, False, ao=0.35, flatten_m=0.12),
    # Roads (#127): the carriageway's tarmac at the set's own 2 m, flattened as the grass is (its wear, in its vertex
    # colours, carries everything larger), its mean TARMAC_MEAN.
    "tarmac": Kind("ambientcg-Asphalt015", None, None, (2.0, 2.0), TARMAC_MEAN, 0.9, False, flatten_m=0.15),
    # Paved surfaces (#127 step 2), each at its tile (textures.FLAT). The footway's finer asphalt at 1 m, flattened
    # as the tarmac is (its wear is its vertex colours'). The path's gravel at its set's own 3 m, flattened to about
    # 0.16 m: its dirt patches drew arcs repeating every 3 m from the air (still, a little, at 0.25 m). Concrete flags
    # drawn at 2.7 m, so each of the photograph's 6 x 6 is a 450 mm flag (BS 7263's; 300 mm read as setts), half of
    # their colour the target's hue (the photograph's flags are pink to buff), and their tones flattened (not their
    # joints: those are narrower than 0.3 m): left whole, the 36 tones drew a checkerboard repeating every 2.7 m.
    "footway": Kind("ambientcg-Asphalt031", None, None, (1.0, 1.0), FOOTWAY_MEAN, 0.9, False, flatten_m=0.1),
    "paving": Kind("polyhaven-concrete_pavement_02", None, None, (2.7, 2.7), PAVING_MEAN, 0.85, False, ao=0.6,
                   paint=0.5, flatten_m=0.15),
    "path": Kind("polyhaven-gravel_ground_01", None, None, (3.0, 3.0), PATH_MEAN, 0.95, False, ao=0.5,
                 flatten_m=0.08),
    # A house's drive (#172): the herringbone pavers at the set's own 1.75 m, their mean DRIVE_MEAN (a redder, darker
    # clay than photographed, one gain over the tile), flattened as the flags are (each paver keeps its own tone: they
    # are under 0.3 m; the moss's and the stains' patches go, which would repeat every 1.75 m down a drive), with the
    # flags' share of their occlusion (the joints).
    "drive": Kind("ambientcg-PavingStones118", None, None, (1.75, 1.75), DRIVE_MEAN, 0.85, False, ao=0.6,
                  flatten_m=0.15),
    # Foliage (#158): the photographed pieces the crown cards' sprays are laid from (textures.py, `cutouts` here);
    # only set_id and roughness are read (a leaf set is never a wall tile).
    "beech": Kind("ambientcg-LeafSet024", None, None, (0.4, 0.4), None, 0.8, False),
    "cypress": Kind("ambientcg-LeafSet019", None, None, (0.4, 0.4), None, 0.85, False),
}
# Car parks (#177, D177.1): the carriageway's tarmac, the same Kind, so its bays cannot drift from its aisles until
# they are meant to (textures, on #177)
KINDS["car_park"] = KINDS["tarmac"]
# Which way a leaf kind's pieces point in its photograph: from the stalk to the tip, as (row, column) steps (the beech
# leaves stand tip up; the cypress sprays lie with their stalks at the right).
TIP = {"beech": (-1, 0), "cypress": (0, -1)}
LEAF_MIN_SHARE = 0.002  # a piece is a cut-out covering at least this share of the photograph (specks are not)
FADE_M = 0.12  # crossfade at the seam of a kind without joints


def kind_available(kind: str) -> bool:
    return kind in KINDS and available(KINDS[kind].set_id)


def _srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _sample(img: np.ndarray, y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Bilinear sample with wrap-around at (row y, column x) arrays of the same shape."""
    h, w = img.shape[:2]
    y0, x0 = np.floor(y).astype(np.int64), np.floor(x).astype(np.int64)
    fy, fx = (y - y0)[..., None], (x - x0)[..., None]
    im = img if img.ndim == 3 else img[..., None]
    y0, x0 = y0 % h, x0 % w
    y1, x1 = (y0 + 1) % h, (x0 + 1) % w
    out = (im[y0, x0] * (1 - fx) * (1 - fy) + im[y0, x1] * fx * (1 - fy)
           + im[y1, x0] * (1 - fx) * fy + im[y1, x1] * fx * fy)
    return out if img.ndim == 3 else out[..., 0]


def _blur_wrap(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur that wraps at the edges (the sets tile), so a downsample does not alias."""
    if sigma < 0.3:
        return img
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(img, sigma=(sigma, sigma) + (0,) * (img.ndim - 2), mode="wrap")


def _phase(profile: np.ndarray, n: int) -> float:
    """The row offset (0 .. one course) at which n evenly spaced rows are darkest: the bed joints, or the shadow
    line under each board."""
    h = len(profile)
    best = None
    for phi in np.arange(0, h / n, 0.5):
        rows = np.round(phi + np.arange(n) * h / n).astype(int) % h
        score = profile[rows].mean()
        if best is None or score < best[0]:
            best = (score, phi)
    return float(best[1])


def _joints(luma: np.ndarray, phi: float, hs: float, courses: int) -> np.ndarray:
    """Each course's bed joint (the one above it) in source rows, found course by course near phi + c * hs as _joint
    finds their mean, increasing, with the first again one photograph further on at the end (courses + 1). The
    photograph's courses are not evenly spaced (a few rows either way): cut on an even grid, the storey's seam, where
    two courses that are not neighbours in the photograph meet, showed one joint's half and most of another's, a joint
    twice as wide that read as a lighter course every storey from afar (#84)."""
    h = len(luma)
    reach = max(2, int(hs / 4))
    t = np.arange(-reach, reach + 1)
    q = np.abs(luma - np.median(luma))
    q = np.convolve(np.concatenate([q[-2:], q, q[:2]]), np.ones(5) / 5, mode="valid")
    out = []
    for c in range(courses):
        at = phi + c * hs
        qc = q[np.round(at + t).astype(int) % h]
        peak = int(np.argmax(qc))
        inside = qc >= qc[peak] / 2
        lo = hi = peak
        while lo > 0 and inside[lo - 1]:
            lo -= 1
        while hi < len(qc) - 1 and inside[hi + 1]:
            hi += 1
        out.append(at + (t[lo] + t[hi]) / 2)
    return np.array(out + [out[0] + h])


def _joint(luma: np.ndarray, phi: float, hs: float) -> tuple[float, float]:
    """(centre, half width) of the bed joints, in source rows, near row phi: where the rows, averaged over every
    course, differ most from the courses' median (mortar lighter or darker than the bricks), and how far either
    side that difference stays above half its peak."""
    h = len(luma)
    n = int(round(h / hs))
    t = np.arange(-int(hs / 2), int(hs / 2))
    q = np.abs(np.mean([luma[np.round(phi + c * hs + t).astype(int) % h] for c in range(n)], axis=0)
               - np.median(luma))
    q = np.convolve(q, np.ones(5) / 5, mode="same")
    peak = int(np.argmax(q))
    inside = q >= q[peak] / 2
    lo = peak
    while lo > 0 and inside[lo - 1]:
        lo -= 1
    hi = peak
    while hi < len(q) - 1 and inside[hi + 1]:
        hi += 1
    return phi + (t[lo] + t[hi]) / 2, (hi - lo + 1) / 2


ROOF_BAND = 0.1  # a roof's courses crossfade over this share of a course either side of the joint between them


def _found_joints(colour: np.ndarray, span: tuple[float, float], courses: int) -> np.ndarray:
    """A roof photograph's course boundaries (#95), in source rows, increasing: the darkest rows, the shadow under each
    course's lower edge, at least 0.6 of an even course apart, within `span` of the image's height (below its ridge
    band, above its edge). Courses run from one to the next, so there is one fewer course than rows returned."""
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks
    h = colour.shape[0]
    profile = gaussian_filter1d(colour.mean(axis=2).mean(axis=1).astype(np.float64), 2, mode="wrap")
    rows, _ = find_peaks(-profile, prominence=0.01, distance=max(1, int(0.6 * h / courses)))
    rows = rows[(rows >= span[0] * h) & (rows <= span[1] * h)]
    if len(rows) < 3:
        raise ValueError(f"found {len(rows)} course joints in the span {span}: not a coursed roof photograph")
    return rows.astype(np.float64)


@lru_cache(maxsize=None)
def wall_tile(kind: str, width_m: float, height_m: float, px_w: int, px_h: int):
    """One tile of the wall kind, exactly width_m x height_m (one bay by one storey), so it repeats seamlessly bay to
    bay and storey to storey: (base colour RGB, normal RGB encoded 0..1 in the OpenGL convention, roughness,
    occlusion), float32 arrays with row 0 at the top of the tile. Deterministic: the same set gives the same pixels.

    Courses are taken whole from the photograph, scaled so a course is course_m high (a whole number of them per
    storey, starting at a bed joint, so the storey's seam lies in a joint). Each course is cut between two perpend
    joints about width_m apart and stretched to fit (a few per cent), so the seam between bays is a joint too.
    A roof (span set, #95) is made the same way from the courses found below its photograph's ridge band, in turn:
    width_m by height_m is then a whole number of courses up the slope, the first starting at the tile's foot."""
    k = KINDS[kind]
    s = SETS[k.set_id]
    colour, normal, rough = load(k.set_id, "color"), load(k.set_id, "normal"), load(k.set_id, "roughness")
    ao = load(k.set_id, "ao") if s.has("ao") else np.ones(rough.shape, np.float32)
    h, w = rough.shape
    ov = 2 if k.courses else 1  # courses are built at twice the size, then averaged 2 x 2 (render: smooth)
    wo, ho = ov * px_w, ov * px_h
    K = k.courses  # the photograph's courses used
    if k.span is not None:  # a roof: its courses found where they are, below the ridge band (_found_joints)
        jc = _found_joints(colour, k.span, k.courses)
        K = len(jc) - 1
        hs = float(np.median(np.diff(jc)))
        n = max(1, round(height_m / k.course_m))
        src_per_m = hs / (height_m / n)
        phi, band = float(jc[0]), ROOF_BAND
    elif k.courses:
        hs = h / k.courses                                   # a course in source pixels
        n = max(1, round(height_m / k.course_m))             # courses per tile
        src_per_m = hs / (height_m / n)                      # source pixels per metre drawn
        prof = (ao if s.has("ao") else colour.mean(axis=2)).mean(axis=1)
        phi = _phase(prof, k.courses)
        band = 0.0
        jc = phi + np.arange(k.courses + 1) * hs  # each course's top (its bed joint), in source rows
        if k.joints:  # courses are split at the middle of a bed joint, and crossfaded across it (below)
            luma = colour.mean(axis=2).mean(axis=1)
            phi, half = _joint(luma, phi, hs)
            band = float(np.clip(half / hs, 0.05, 0.25))
            jc = _joints(luma, phi, hs, k.courses)
    else:
        n, hs = None, None
        src_per_m = h / k.size_m[1]
        phi = 0.0
    lt, ht = width_m * src_per_m / k.stretch, height_m * src_per_m  # the tile's extent in source pixels
    maps = [colour, normal, rough, ao]
    maps = [_blur_wrap(m, 0.5 * max(lt / wo, ht / ho) - 0.25) for m in maps]  # pre-filter for the resampling

    rows = np.arange(ho) + 0.5
    cols = np.arange(wo) + 0.5
    if n:  # source rows: course j of the tile is the photograph's course j % courses, from its bed joint to the next
        jt = np.floor(rows * n / ho).astype(int)  # the tile's course (0 .. n-1)
        ft = rows * n / ho - jt                    # and how far down it
        src_course = jt % K
        ys = jc[src_course] + ft * (jc[src_course + 1] - jc[src_course])
    else:
        ys = phi + rows * ht / ho
        src_course = np.zeros(ho, int)
    u = cols * lt / wo  # the tile's columns in source pixels, 0 .. lt
    fw = FADE_M * src_per_m

    def fade(a, b, t):  # a * (1 - t) + b * t
        t = t if a.ndim == 2 else t[..., None]
        return a * (1 - t) + b * t

    if n:
        # Each source course c becomes one periodic strip lt long, from a to b in the photograph, starting at
        # column d of the tile: joints: a and b are perpend joints near 0 and lt and d = a, so every course keeps
        # its place and the half-brick stagger between courses survives (cutting all at 0 lined the joints up into
        # one vertical seam); boards: a = 0, b = lt, the last FADE_M crossfaded, and d staggered by the golden ratio
        # so each board's seam lies elsewhere, like the butt joints of real weatherboarding.
        a_c, b_c, d_c = np.zeros(K), np.full(K, lt), np.zeros(K)
        if k.joints:
            half = 1.5 * hs  # half a brick: a stretcher is about three courses long
            aoj = _blur_wrap(ao, 1.0)
            for c in range(K):
                p = aoj[(np.arange(max(1, int(0.4 * hs))) + int(jc[c] + 0.3 * hs)) % h].mean(axis=0)
                for i, at in enumerate((0.0, lt)):
                    xs = np.arange(int(np.floor(at - half)), int(np.ceil(at + half)) + 1)
                    (a_c if i == 0 else b_c)[c] = xs[int(np.argmin(p[xs % w]))]
            d_c = a_c.copy()
        else:  # boards: one strip per board from the photograph without its vertical joint, stretched over lt
            edges = np.abs(np.diff(colour.mean(axis=2), axis=1, append=colour.mean(axis=2)[:, :1])).mean(axis=0)
            joint_x = int(np.argmax(np.convolve(np.concatenate([edges[-2:], edges, edges[:2]]), np.ones(5) / 5,
                                                mode="valid")))
            margin = fw + 24
            a_c[:] = joint_x + margin
            b_c[:] = joint_x + w - margin
            d_c = (np.arange(K) * 0.6180339887 % 1.0) * lt
        def columns(course):  # source columns for each row, cut as its course is
            a, b, d = a_c[course][:, None], b_c[course][:, None], d_c[course][:, None]
            rel = (u[None, :] - d) % lt
            return a + rel * (b - a) / lt, rel, b - a

        xg, rel, span = columns(src_course)
        yg = np.broadcast_to(ys[:, None], xg.shape)
        out = [_sample(m, yg, xg) for m in maps]
        if band:  # within a bed joint, crossfade to the neighbouring course's columns: half and half at its middle
            f, j = ft, jt
            nb = np.where(f < 0.5, j - 1, j + 1) % n
            wgt = np.clip(0.5 - np.minimum(f, 1 - f) / (2 * band), 0, 0.5)
            rows_b = np.nonzero(wgt > 0)[0]
            xb, _, _ = columns(nb[rows_b] % K)
            y_nb = ys[rows_b]
            if k.span is not None:  # roofs: where two courses that are not neighbours in the photograph meet (its
                # courses taken in turn come round again), each is carried on past the cut, its rows as well as its
                # columns, as a neighbour's are (for neighbours this is the same row). Else the seam's joint showed
                # twice as strong as any other (roof_slates_03: 23 against 10).
                here, there = src_course[rows_b], nb[rows_b] % K
                y_nb = np.where(ft[rows_b] < 0.5, jc[there + 1] + (y_nb - jc[here]), jc[there] - (jc[here + 1] - y_nb))
            yb = np.broadcast_to(y_nb[:, None], xb.shape)
            for i, m in enumerate(maps):
                other = _sample(m, yb, xb)
                ww = wgt[rows_b][:, None] if other.ndim == 2 else wgt[rows_b][:, None, None]
                out[i] = out[i].copy()
                out[i][rows_b] = out[i][rows_b] * (1 - ww) + other * ww
        if not k.joints:
            t = np.clip((rel - (lt - fw)) / fw, 0, 1)
            out = [fade(o, bf, t) for o, bf in zip(out, [_sample(m, yg, xg - span) for m in maps])]
    else:  # render: no courses; crossfade the last FADE_M of each row, then of the tile's height
        xg = np.broadcast_to(u[None, :], (ho, wo))
        yg = np.broadcast_to(ys[:, None], xg.shape)
        tu = np.broadcast_to(np.clip((u - (lt - fw)) / fw, 0, 1)[None, :], xg.shape)

        def across(yy):
            return [fade(g, bf, tu) for g, bf in zip([_sample(m, yy, xg) for m in maps],
                                                     [_sample(m, yy, xg - lt) for m in maps])]
        out = across(yg)
        tv = np.broadcast_to(np.clip((rows * ht / ho - (ht - fw)) / fw, 0, 1)[:, None], xg.shape)
        out = [fade(o, bl, tv) for o, bl in zip(out, across(yg - ht))]
    out = [o.reshape(px_h, ov, px_w, ov, *o.shape[2:]).mean(axis=(1, 3)) for o in out]
    base, nrm, rgh, occ = out
    if k.flatten_m:
        base, nrm, rgh, occ = _flatten(base, nrm, rgh, occ, k.flatten_m * px_h / height_m)
    if k.laps and n:  # the shadow under each lap: from each board's lower edge (a course boundary) down a few mm
        r = (np.arange(px_h) + 0.5) % (px_h / n)
        shade = k.laps * np.exp(-r / (k.lap_m * px_h / height_m))[:, None]
        base = base * (1 - shade[..., None])
        occ = occ * (1 - shade)
    if k.colour is not None:  # pull the mean colour to the target in linear light, keeping the variation
        lin = _srgb_to_linear(base)
        sat = (base.max(axis=2) - base.min(axis=2)) / np.maximum(base.max(axis=2), 1e-6)
        wb = np.clip((sat - 0.15) / 0.15, 0, 1)[..., None]
        if k.mortar is None or wb.sum() < 1 or (1 - wb).sum() < 1:  # (all brick or all joint: one pull)
            gain = _srgb_to_linear(np.array(k.colour, np.float32) / 255) / lin.reshape(-1, 3).mean(axis=0)
        else:  # bricks (saturated) and mortar (grey) each to their own target, blended by saturation
            gb = (_srgb_to_linear(np.array(k.colour, np.float32) / 255)
                  / ((lin * wb).reshape(-1, 3).sum(axis=0) / wb.sum()))
            gm = (_srgb_to_linear(np.array(k.mortar, np.float32) / 255)
                  / ((lin * (1 - wb)).reshape(-1, 3).sum(axis=0) / (1 - wb).sum()))
            gain = wb * gb + (1 - wb) * gm
        base = _linear_to_srgb(lin * gain)
        if k.paint:  # the target's hue with the photograph's light and shade (its mean is the target's already)
            lin = _srgb_to_linear(base)
            tgt = _srgb_to_linear(np.array(k.colour, np.float32) / 255)
            lum = np.array([0.2126, 0.7152, 0.0722], np.float32)
            painted = (lin @ lum)[..., None] * (tgt / float(tgt @ lum))
            base = _linear_to_srgb(lin * (1 - k.paint) + painted * k.paint)
    rgh = np.clip(rgh + (k.roughness - rgh.mean()), 0.02, 1.0)
    occ = 1 - (1 - occ) * k.ao
    v = nrm * 2 - 1
    v /= np.linalg.norm(v, axis=2, keepdims=True) + 1e-9
    nrm = (v + 1) / 2
    return tuple(np.ascontiguousarray(a, dtype=np.float32) for a in (base, nrm, rgh, occ))


def _flatten(base, nrm, rgh, occ, sigma_px: float):
    """The maps with their variation wider than about 2 sigma taken out (wrapping: the tile repeats): colour and
    occlusion divided by their blurred selves, roughness and the normals' tilt less theirs, each mean kept."""
    from scipy.ndimage import gaussian_filter

    def low(a):
        return gaussian_filter(a, (sigma_px, sigma_px) + (0,) * (a.ndim - 2), mode="wrap")
    lin = _srgb_to_linear(base)
    lin = lin / np.maximum(low(lin), 1e-4) * lin.reshape(-1, 3).mean(axis=0)
    occ = np.clip(occ / np.maximum(low(occ), 1e-4) * occ.mean(), 0, 1)
    rgh = np.clip(rgh - low(rgh) + rgh.mean(), 0, 1)
    v = nrm * 2 - 1
    v[..., :2] = v[..., :2] - low(v[..., :2])
    v[..., 2] = np.maximum(v[..., 2], 0.2)
    v /= np.linalg.norm(v, axis=2, keepdims=True)
    return _linear_to_srgb(lin), (v + 1) / 2, rgh, occ


@lru_cache(maxsize=None)
def cutouts(kind: str) -> tuple[tuple[np.ndarray, np.ndarray], ...]:
    """A leaf kind's photographed pieces (#158), each (RGB, alpha) float32 in [0, 1], turned so its stalk is at the
    bottom middle and its tip at the top (TIP), in the photograph's order: every connected piece of the opacity map
    over half (specks under LEAF_MIN_SHARE of the photograph left out), alpha from the opacity map, and its colour bled
    out from the leaf into the transparent pixels round it (so a resampled edge never takes in the white background)."""
    from scipy import ndimage
    k = KINDS[kind]
    colour, opacity = load(k.set_id, "color"), load(k.set_id, "opacity")
    lab, n = ndimage.label(opacity > 0.5)
    turns = {(-1, 0): 0, (0, -1): 3, (1, 0): 2, (0, 1): 1}[TIP[kind]]  # quarter turns anticlockwise: tip up
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        mine = lab[sl] == i + 1
        if mine.sum() < LEAF_MIN_SHARE * opacity.size:
            continue
        pad = 3
        r0, r1 = max(sl[0].start - pad, 0), min(sl[0].stop + pad, opacity.shape[0])
        c0, c1 = max(sl[1].start - pad, 0), min(sl[1].stop + pad, opacity.shape[1])
        a = opacity[r0:r1, c0:c1] * ndimage.binary_dilation(lab[r0:r1, c0:c1] == i + 1, iterations=2)
        _, (ri, ci) = ndimage.distance_transform_edt(a <= 0.5, return_indices=True)
        rgb = colour[r0:r1, c0:c1][ri, ci]
        out.append((np.ascontiguousarray(np.rot90(rgb, turns)), np.ascontiguousarray(np.rot90(a, turns))))
    if not out:
        raise ValueError(f"{kind}: no cut-out piece in {k.set_id}'s opacity map")
    return tuple(out)


def clear_caches() -> None:
    """Forget what was read and made (tests swap TEXTURES_DIR and SETS)."""
    available.cache_clear()
    load.cache_clear()
    wall_tile.cache_clear()
    cutouts.cache_clear()
