"""The Blender half of render_glb.py: runs INSIDE Blender's own Python, started as

    blender -b --factory-startup --python-exit-code 1 --python render_glb_blender.py -- <job.json>

Imports each part's glbs (a region, or the world's surround) at its offset, places the trees as Unreal does (one
instance per trees.json row, scaled (r, r, h), turned by its yaw), lights it as `vuckfield_ue._spawn_environment`
does (a sun at pitch -35, yaw -140, and a sky), and renders every camera of the job to <out_dir>/<id>.png.

Uses the standard library, bpy and mathutils only; never the vuckfield package (Blender's Python has none of the
pipeline's dependencies). render_glb.py writes the job: every coordinate in it is already in this scene's frame.

The frame: Blender metres, x east, y north, z up (metres above Ordnance Datum), from the job's origin (BNG). It is
Unreal's world frame mirrored in y (Unreal: x east, y south, cm), so a glb Blender imports (glTF y-up, z south ->
Blender z-up, y north) lands where Unreal's importer puts it, and a camera turned by Unreal's yaw turns by -yaw here.
"""
import json
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

GROUND_ROLES = ("terrain", "roads", "rail", "water")  # what "metres above the ground" stands on (not roofs, crowns)


def log(msg):
    print(f"RENDER_GLB {msg}", flush=True)


def new_objects(before):
    return [o for o in bpy.data.objects if o.name not in before]


def import_glb(path, offset, role, part):
    """Import one glb; its root objects move by `offset` (metres). Returns the new objects."""
    before = {o.name for o in bpy.data.objects}
    bpy.ops.import_scene.gltf(filepath=path, merge_vertices=False, import_shading="NORMALS")
    new = new_objects(before)
    shift = Matrix.Translation(Vector(offset))
    for o in new:
        o["vf_role"] = role
        o["vf_part"] = part
        if o.parent is None:
            o.matrix_world = shift @ o.matrix_world
    return new


def instancer_group():
    """Geometry nodes: one instance of the 'Prototype' object on every point, turned by the point's vf_rot (Euler,
    radians) and scaled by its vf_scale."""
    ng = bpy.data.node_groups.get("vf_instancer")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("vf_instancer", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Prototype", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    gin, gout = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "ORIGINAL"
    place = nodes.new("GeometryNodeInstanceOnPoints")
    attrs = {}
    for name in ("vf_rot", "vf_scale"):
        a = nodes.new("GeometryNodeInputNamedAttribute")
        a.data_type = "FLOAT_VECTOR"
        a.inputs["Name"].default_value = name
        attrs[name] = a
    links.new(gin.outputs["Geometry"], place.inputs["Points"])
    links.new(gin.outputs["Prototype"], info.inputs["Object"])
    links.new(info.outputs["Geometry"], place.inputs["Instance"])
    links.new(attrs["vf_rot"].outputs["Attribute"], place.inputs["Rotation"])
    links.new(attrs["vf_scale"].outputs["Attribute"], place.inputs["Scale"])
    links.new(place.outputs["Instances"], gout.inputs["Geometry"])
    return ng


def place_trees(part, offset):
    """As vuckfield_ue._place_trees: every row (x, y, z cm in the part's Unreal frame, h, r m, variant, yaw deg) gets
    a trunk and its crown variant, at (x, -y, z) / 100 + offset, scale (r, r, h), turned by -yaw about z."""
    trees = part["trees"]
    with open(os.path.join(part["dir"], trees["file"]), encoding="utf-8") as f:
        rows = json.load(f)["trees"]
    protos = {}
    for key, file in sorted(trees["prototypes"].items()):
        new = import_glb(os.path.join(part["dir"], file), (0.0, 0.0, 0.0), "tree_prototype", part["id"])
        meshes = [o for o in new if o.type == "MESH"]
        if len(meshes) != 1:
            raise RuntimeError(f"{part['id']}: {file} imported as {len(meshes)} meshes, expected 1")
        proto = meshes[0]
        proto.matrix_world = Matrix.Identity(4)
        proto.hide_render = True
        proto.hide_set(True)
        protos[key] = proto
    ng = instancer_group()
    socket = next(i.identifier for i in ng.interface.items_tree if i.name == "Prototype")
    counts = {}
    for key, proto in protos.items():
        mine = rows if key == "trunk" else [r for r in rows if f"crown_{int(r[5])}" == key]
        if not mine:
            continue
        mesh = bpy.data.meshes.new(f"{part['id']}_{key}_points")
        mesh.vertices.add(len(mine))
        mesh.vertices.foreach_set("co", [v for r in mine for v in
                                         (r[0] / 100 + offset[0], -r[1] / 100 + offset[1], r[2] / 100 + offset[2])])
        rot = mesh.attributes.new("vf_rot", "FLOAT_VECTOR", "POINT")
        rot.data.foreach_set("vector", [v for r in mine for v in (0.0, 0.0, -math.radians(r[6]))])
        scale = mesh.attributes.new("vf_scale", "FLOAT_VECTOR", "POINT")
        scale.data.foreach_set("vector", [v for r in mine for v in (r[4], r[4], r[3])])
        obj = bpy.data.objects.new(f"{part['id']}_trees_{key}", mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj["vf_role"] = "trees"
        mod = obj.modifiers.new("instances", "NODES")
        mod.node_group = ng
        mod[socket] = proto
        counts[key] = len(mine)
    return counts


def environment(env):
    """A sun along `env['sun_forward']` (Unreal's DirectionalLight, pitch -35 yaw -140, in this frame) and a sky."""
    sc = bpy.context.scene
    light = bpy.data.lights.new("Sun", "SUN")
    light.energy = env["sun_strength"]
    light.angle = math.radians(env["sun_angle_deg"])
    light.color = env["sun_colour"]
    sun = bpy.data.objects.new("Sun", light)
    sc.collection.objects.link(sun)
    sun.rotation_euler = Vector(env["sun_forward"]).to_track_quat("-Z", "Y").to_euler()

    world = bpy.data.worlds.new("Sky")
    sc.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputWorld")
    bg = nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = env["sky_strength"]
    links.new(bg.outputs["Background"], out.inputs["Surface"])
    # Gradients on the view direction's height: deterministic, the same in EEVEE and Cycles, and close to what
    # Unreal's SkyAtmosphere draws (pale at the horizon, blue overhead). Below the horizon the camera sees what a
    # region level shows past its edge (the atmosphere's dark planet), while the light from below is the ground
    # bounce Unreal's SkyLight gives its lower hemisphere.
    coord = nodes.new("ShaderNodeTexCoord")
    norm = nodes.new("ShaderNodeVectorMath")
    norm.operation = "NORMALIZE"
    sep = nodes.new("ShaderNodeSeparateXYZ")
    remap = nodes.new("ShaderNodeMapRange")
    remap.inputs["From Min"].default_value = -1.0
    remap.inputs["From Max"].default_value = 1.0
    links.new(coord.outputs["Generated"], norm.inputs[0])
    links.new(norm.outputs["Vector"], sep.inputs["Vector"])
    links.new(sep.outputs["Z"], remap.inputs["Value"])

    def seen_colour(rgb):  # the sky the camera sees: Unreal's colours survive AgX only darker and more saturated
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        return [max(0.0, env["seen_gain"] * (lum + env["seen_saturation"] * (c - lum))) for c in rgb]

    def gradient(below, seen):
        ramp = nodes.new("ShaderNodeValToRGB")
        sky = [[h, seen_colour(c) if seen else c] for h, c in env["sky_ramp"]]
        stops = [[-1.0, below], [-0.01, below]] + sky  # [height -1..1, (r, g, b) linear]
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.0, (*stops[0][1], 1.0)
        els[1].position, els[1].color = 1.0, (*stops[-1][1], 1.0)
        for h, rgb in stops[1:-1]:
            e = els.new((h + 1) / 2)
            e.color = (*rgb, 1.0)
        links.new(remap.outputs["Result"], ramp.inputs["Fac"])
        return ramp

    seen, lighting = gradient(env["below_seen"], True), gradient(env["below_light"], False)
    path = nodes.new("ShaderNodeLightPath")
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(lighting.outputs["Color"], mix.inputs[6])
    links.new(seen.outputs["Color"], mix.inputs[7])
    links.new(mix.outputs[2], bg.inputs["Color"])


def render_settings(r):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = r["width"], r["height"]
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.view_settings.view_transform = r["view_transform"]
    sc.view_settings.look = r["look"]
    sc.view_settings.exposure = r["exposure"]
    sc.view_settings.gamma = 1.0
    if r["engine"] == "cycles":
        sc.render.engine = "CYCLES"
        device = enable_gpu()
        sc.cycles.device = "GPU" if device else "CPU"
        sc.cycles.samples = r["samples"]
        sc.cycles.use_adaptive_sampling = False
        sc.cycles.seed = 0
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces = 4
        log(f"cycles on {device or 'CPU'}")
    else:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
        ee = sc.eevee
        ee.taa_render_samples = r["samples"]
        ee.use_shadows = True
        ee.shadow_ray_count = 1
        ee.shadow_step_count = 6
        ee.use_raytracing = r["raytracing"]
        if r["raytracing"]:
            ee.ray_tracing_method = "SCREEN"
            ee.ray_tracing_options.resolution_scale = "2"
            ee.fast_gi_method = "GLOBAL_ILLUMINATION"
    try:
        bpy.context.preferences.system.anisotropic_filter = "FILTER_16"
    except (AttributeError, TypeError):
        pass


def enable_gpu():
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return None
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return None


def _upstream_images(socket):
    """Image texture nodes feeding a socket, through any nodes between (normal map, separate colour, mix)."""
    found, todo, seen = [], [socket], set()
    while todo:
        s = todo.pop()
        for link in s.links:
            node = link.from_node
            if node.name in seen:
                continue
            seen.add(node.name)
            if node.type == "TEX_IMAGE" and node.image is not None:
                found.append(node.image.name)
            todo.extend(i for i in node.inputs if i.is_linked)
    return sorted(set(found))


def material_maps():
    """Per material: the images feeding its Principled BSDF's base colour, normal, roughness and metallic (what the
    glTF importer wired from baseColorTexture, normalTexture and metallicRoughnessTexture)."""
    out = {}
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        out[m.name] = {k: _upstream_images(bsdf.inputs[s]) for k, s in
                       (("base_colour", "Base Color"), ("normal", "Normal"), ("roughness", "Roughness"),
                        ("metallic", "Metallic"))}
    return out


def ground_height(ground, x, y):
    """The highest ground surface (terrain, roads, rail, water) over (x, y), or None."""
    best = None
    for o in ground:
        inv = o.matrix_world.inverted()
        origin = inv @ Vector((x, y, 10000.0))
        direction = (inv.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        hit, loc, _normal, _index = o.ray_cast(origin, direction)
        if hit:
            z = (o.matrix_world @ loc).z
            best = z if best is None else max(best, z)
    return best


def resolve(cam, ground):
    """A camera's eye and forward vector. `from`/`look`: [x, y, h, 'ground' | 'aod'] -> heights from the drawn
    ground; else `location` and `forward` are given."""
    if "location" in cam:
        return Vector(cam["location"]), Vector(cam["forward"])
    pts = []
    for which in ("from", "look"):
        x, y, h, mode = cam[which]
        if mode == "ground":
            g = ground_height(ground, x, y)
            if g is None:
                raise RuntimeError(f"camera {cam['id']}: no ground under its {which} point in the loaded parts; "
                                   "give an absolute height (e.g. 120aod) or load the region it stands in")
            h = g + h
        pts.append(Vector((x, y, h)))
    eye, look = pts
    if (look - eye).length < 1e-6:
        raise RuntimeError(f"camera {cam['id']}: --from and --look are the same point")
    return eye, (look - eye).normalized()


def main():
    job_path = sys.argv[sys.argv.index("--") + 1]
    with open(job_path, encoding="utf-8") as f:
        job = json.load(f)
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    timings, counts = {}, {}
    for part in job["parts"]:
        t = time.time()
        for role, file in part["files"]:
            import_glb(os.path.join(part["dir"], file), part["offset_m"], role, part["id"])
        if part.get("trees") and job["render"]["trees"]:
            counts[part["id"]] = place_trees(part, part["offset_m"])
        timings[f"import {part['id']}"] = round(time.time() - t, 1)
        log(f"imported {part['id']} in {time.time() - t:.1f} s")
    environment(job["environment"])
    render_settings(job["render"])
    ground = [o for o in bpy.data.objects if o.type == "MESH" and o.get("vf_role") in GROUND_ROLES]
    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = job["render"]["sensor_mm"]
    cam_data.lens = job["render"]["lens_mm"]
    cam_data.clip_end = job["render"]["clip_end_m"]
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    sc.collection.objects.link(cam_obj)
    sc.camera = cam_obj
    timings["scene"] = round(time.time() - t0, 1)
    if job.get("save_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=job["save_blend"])
    shots = []
    for cam in job["cameras"]:
        t = time.time()
        eye, forward = resolve(cam, ground)
        cam_obj.location = eye
        cam_obj.rotation_euler = forward.to_track_quat("-Z", "Y").to_euler()
        above = ground_height(ground, eye.x, eye.y)
        above = eye.z - above if above is not None else 100.0
        # depth precision: a near plane 1/50 of the height over the ground keeps roads (3 cm over the terrain) off it
        cam_data.clip_start = min(10.0, max(0.1, 0.02 * above))
        path = os.path.join(job["out_dir"], f"{cam['id']}.png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t
        shots.append({"id": cam["id"], "file": path, "eye": list(eye), "forward": list(forward),
                      "clip_start_m": cam_data.clip_start, "seconds": round(dt, 1)})
        log(f"shot {cam['id']} in {dt:.1f} s: {path}")
    summary = {"blender": bpy.app.version_string, "engine": sc.render.engine, "timings_s": timings,
               "trees": counts, "materials": material_maps(), "shots": shots, "total_s": round(time.time() - t0, 1)}
    with open(os.path.join(job["out_dir"], "blender.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    log(f"done in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
