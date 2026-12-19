"""Build the three robot models in Blender and export them as .glb for the Godot replay.

    /Applications/Blender.app/Contents/MacOS/Blender -b -P godot/tools/make_robots.py

All geometry and textures are made here (no downloaded assets). The look is an original "industrial
sci-fi" take on mining machines: angular armour plates over a gunmetal hull, light-grey and safety-yellow
panels, hazard chevrons, light bars, and glowing status strips.

Sizes follow the simulation (0.5 m x 0.7 m drifts, ~0.3 t robots, 0.1 t per haul):
  digger  0.37 m wide, tracked, tethered (cable reel), cutter drum on a boom
  hauler  0.36 m wide, six wheels, a tipping ore hold sized for ~0.1 t of broken rock
  scout   0.31 m wide, four wheels, sensor mast and a side-mounted probe drill
Units are metres; each robot stands on the floor at the origin and faces +Y in Blender, which becomes
-Z (forward) in Godot. Named parts the replay drives (origin = pivot):
  "drum" (spins about X), "drill" (spins about its own axis), "bucket" (tips about its rear hinge)
  with child "load" (scaled by how full the hold is), and "status_*" (lit in the robot's state colour).
"""
import math
import random
from pathlib import Path

import bmesh
import bpy

OUT = Path(__file__).resolve().parents[1] / "assets" / "models"
OUT.mkdir(parents=True, exist_ok=True)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def mat(name, rgb, metal=0.2, rough=0.5, emit=None, strength=3.0, image=None):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if image is not None:
        tex = m.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def hazard_image():
    img = bpy.data.images.get("hazard")
    if img:
        return img
    w, h = 128, 32
    img = bpy.data.images.new("hazard", w, h)
    y_, k_ = srgb("#fab219"), (0.012, 0.012, 0.013)
    px = []
    for j in range(h):
        for i in range(w):
            c = y_ if ((i + j) // 16) % 2 == 0 else k_
            px += [c[0], c[1], c[2], 1.0]
    img.pixels = px
    img.pack()
    return img


HULL = lambda: mat("hull_gunmetal", srgb("#666b72"), 0.55, 0.38)   # bare gunmetal armour
PLATE = lambda: mat("plate_blackened", srgb("#2c2f34"), 0.7, 0.42)   # blackened steel plates
YELLOW = lambda: mat("paint_yellow", srgb("#fab219"), 0.25, 0.4)
# hazard-striped trim: Godot paints the stripes (object-space triplanar), so any part can carry them
TRIM = lambda: mat("trim_hazard", srgb("#fab219"), 0.25, 0.45)
BRASS = lambda: mat("brass", srgb("#b8923f"), 0.9, 0.32)
RUBBER = lambda: mat("rubber", (0.018, 0.018, 0.02), 0.0, 0.85)
STEEL = lambda: mat("steel", (0.55, 0.57, 0.6), 0.9, 0.28)
DARKSTEEL = lambda: mat("dark_steel", (0.08, 0.085, 0.09), 0.85, 0.35)
ORANGE = lambda: mat("cable_orange", srgb("#e8611a"), 0.1, 0.5)
LENS = lambda: mat("lens_cyan", (0.02, 0.06, 0.08), 0.2, 0.1, emit=(0.35, 0.85, 1.0), strength=4.0)
LIGHT = lambda: mat("light_white", (0.9, 0.9, 0.85), 0.0, 0.2, emit=(1.0, 0.95, 0.85), strength=2.5)
STATUS = lambda: mat("status_lamp", (0.8, 0.8, 0.8), 0.0, 0.3, emit=(1.0, 1.0, 1.0), strength=2.0)
HAZARD = lambda: mat("hazard_decal", (1, 1, 1), 0.2, 0.5, image=hazard_image())
ROCK = lambda: mat("rock_load", (0.25, 0.24, 0.22), 0.0, 0.95)


def finish(obj, material, bevel=0.006, segs=1, smooth=False):
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(35)
    for p in obj.data.polygons:
        p.use_smooth = smooth
    return obj


def link(obj, parent):
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj


def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def slab(name, profile, width, material, x0=0.0, bevel=0.006, parent=None):
    """Extrude a side silhouette (list of (y, z) points, counter-clockwise) across X."""
    bm = bmesh.new()
    left = [bm.verts.new((x0 - width / 2, y, z)) for y, z in profile]
    right = [bm.verts.new((x0 + width / 2, y, z)) for y, z in profile]
    bm.faces.new(left)
    bm.faces.new(list(reversed(right)))
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((left[i], left[j], right[j], right[i]))
    return link(finish(new_obj(name, bm), material, bevel), parent)


def box(name, size, loc, material, bevel=0.004, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    return link(finish(o, material, bevel), parent)


def cyl(name, r, depth, loc, axis, material, verts=20, bevel=0.003, parent=None):
    rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(rotation=True)
    return link(finish(o, material, bevel), parent)


def decal(name, center, size, facing, material, parent=None, tile=1.0):
    """A flat quad (e.g. hazard chevrons) a hair off a surface. facing: +x, -x, +y, -y or +z."""
    w, h = size
    bm = bmesh.new()
    cx, cy, cz = center
    if facing in ("+y", "-y"):
        pts = [(cx - w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz + h / 2), (cx - w / 2, cy, cz + h / 2)]
    elif facing in ("+x", "-x"):
        pts = [(cx, cy - w / 2, cz - h / 2), (cx, cy + w / 2, cz - h / 2), (cx, cy + w / 2, cz + h / 2), (cx, cy - w / 2, cz + h / 2)]
    else:
        pts = [(cx - w / 2, cy - h / 2, cz), (cx + w / 2, cy - h / 2, cz), (cx + w / 2, cy + h / 2, cz), (cx - w / 2, cy + h / 2, cz)]
    vs = [bm.verts.new(p) for p in pts]
    if facing in ("+y", "-x"):
        vs = list(reversed(vs))
    f = bm.faces.new(vs)
    uv = bm.loops.layers.uv.new()
    reps = tile * (w / h) / 4.0
    order = [(0, 0), (reps, 0), (reps, 1), (0, 1)]
    if facing in ("+y", "-x"):
        order = list(reversed(order))
    for loop, (u, v) in zip(f.loops, order):
        loop[uv].uv = (u, v)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(material)
    return link(o, parent)


def set_origin(o, point):
    """Move an object's origin to a world point without moving its mesh."""
    bpy.context.scene.cursor.location = point
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")


def wheel(name, x, y, r, w, hub_mat):
    t = cyl(name, r, w, (x, y, r), "x", RUBBER(), verts=18, bevel=0.008)
    for k in range(16):   # tread blocks
        a = k * math.tau / 16
        box(f"{name}_tread{k}", (w * 1.02, 0.01, 0.005), (x, y + math.sin(a) * r, r + math.cos(a) * r), RUBBER(), 0.0,
            rot=(a, 0, 0))
    side = 1 if x > 0 else -1
    cyl(name + "_hub", r * 0.55, w * 0.3, (x + side * w * 0.4, y, r), "x", hub_mat, verts=8, bevel=0.002)
    cyl(name + "_cap", r * 0.2, w * 0.3, (x + side * w * 0.5, y, r), "x", DARKSTEEL(), verts=6, bevel=0.0)
    return t


def rocks_cluster(name, center, spread, n, size, seed):
    """Several faceted stones merged into one object (a load of broken rock)."""
    rnd = random.Random(seed)
    objs = []
    for k in range(n):
        loc = (center[0] + rnd.uniform(-spread[0], spread[0]), center[1] + rnd.uniform(-spread[1], spread[1]),
               center[2] + rnd.uniform(0, spread[2]))
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1, location=loc)
        o = bpy.context.active_object
        for v in o.data.vertices:
            v.co.x *= 1 + rnd.uniform(-0.3, 0.3)
            v.co.y *= 1 + rnd.uniform(-0.3, 0.3)
            v.co.z *= 1 + rnd.uniform(-0.35, 0.1)
        s = rnd.uniform(size[0], size[1])
        o.scale = (s, s * rnd.uniform(0.8, 1.2), s * rnd.uniform(0.6, 0.9))
        o.rotation_euler = (rnd.uniform(0, 6.3), rnd.uniform(0, 6.3), rnd.uniform(0, 6.3))
        objs.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.name = name
    return finish(o, ROCK(), 0.0)


def export(name):
    bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"), export_format="GLB", export_apply=True,
                              export_yup=True, use_selection=False)
    print("exported", name)


# ------------------------------------------------------------------ digger: tethered tracked cutter
def digger():
    reset()
    for sx in (-0.14, 0.14):
        side = 1 if sx > 0 else -1
        # track pod with grousers, idlers at each end
        slab(f"track_{side}", [(-0.22, 0.03), (-0.2, 0.0), (0.2, 0.0), (0.22, 0.03), (0.22, 0.075), (0.2, 0.1),
                               (-0.2, 0.1), (-0.22, 0.075)], 0.065, RUBBER(), x0=sx, bevel=0.01)
        for k in range(10):
            box(f"grouser_{side}_{k}", (0.067, 0.011, 0.01), (sx, -0.19 + k * 0.042, 0.101), DARKSTEEL(), 0.0)
        for y in (-0.19, 0.19):
            cyl(f"idler_{side}_{y}", 0.03, 0.07, (sx, y, 0.05), "x", DARKSTEEL(), verts=12)
        # armoured skirt over the track, angled at the front
        slab(f"skirt_{side}", [(-0.21, 0.055), (0.16, 0.055), (0.215, 0.095), (0.19, 0.125), (-0.2, 0.125)], 0.01,
             PLATE(), x0=sx + side * 0.039, bevel=0.003)
        decal(f"skirt_hazard_{side}", (sx + side * 0.0445, 0.16, 0.09), (0.06, 0.022), "+x" if side > 0 else "-x", HAZARD())
    # main hull: a low wedge, its glacis sloping down to the cutter
    slab("hull", [(-0.2, 0.09), (0.15, 0.09), (0.19, 0.125), (0.16, 0.195), (0.02, 0.232), (-0.2, 0.232)], 0.23, HULL(),
         bevel=0.008)
    slab("glacis", [(0.035, 0.231), (0.155, 0.2), (0.163, 0.211), (0.04, 0.242)], 0.2, TRIM(), bevel=0.003)
    slab("deck_plate", [(-0.19, 0.231), (0.0, 0.231), (0.0, 0.246), (-0.19, 0.246)], 0.19, PLATE(), bevel=0.003)
    box("lightbar", (0.15, 0.008, 0.012), (0, 0.168, 0.188), LIGHT(), 0.0, rot=(math.radians(-25), 0, 0))
    for side in (-1, 1):
        box(f"status_{side}", (0.004, 0.22, 0.012), (side * 0.117, -0.05, 0.2), STATUS(), 0.0)
    # face XRF sensor turret on the front deck
    slab("sensor_turret", [(0.03, 0.24), (0.1, 0.24), (0.11, 0.255), (0.09, 0.285), (0.03, 0.285)], 0.07, HULL(),
         x0=0.065, bevel=0.004)
    box("sensor_lens", (0.04, 0.006, 0.018), (0.065, 0.105, 0.268), LENS(), 0.0, rot=(math.radians(-30), 0, 0))
    # tether: cable reel between cheek plates at the back, cable guide arm with a roller
    for side in (-1, 1):
        slab(f"reel_cheek_{side}", [(-0.21, 0.24), (-0.04, 0.24), (-0.06, 0.33), (-0.12, 0.37), (-0.19, 0.34)], 0.012,
             PLATE(), x0=side * 0.075, bevel=0.003)
    cyl("reel_cable", 0.058, 0.13, (0, -0.125, 0.3), "x", ORANGE(), verts=24, bevel=0.0)
    for k in range(7):   # wound turns
        cyl(f"reel_turn_{k}", 0.06, 0.006, (-0.054 + k * 0.018, -0.125, 0.3), "x", ORANGE(), verts=24, bevel=0.0)
    cyl("reel_hub", 0.022, 0.16, (0, -0.125, 0.3), "x", BRASS(), verts=10)
    box("cable_arm", (0.03, 0.08, 0.02), (0, -0.235, 0.2), HULL(), 0.004, rot=(math.radians(35), 0, 0))
    cyl("cable_roller", 0.012, 0.05, (0, -0.265, 0.175), "x", STEEL(), verts=10)
    decal("rear_hazard", (0, -0.2005, 0.16), (0.2, 0.04), "-y", HAZARD())
    # radio puck and beacon magazine
    cyl("radio", 0.02, 0.012, (-0.06, -0.02, 0.252), "z", DARKSTEEL(), verts=12)
    cyl("radio_ring", 0.012, 0.004, (-0.06, -0.02, 0.26), "z", LENS(), verts=12, bevel=0.0)
    box("beacon_tray", (0.05, 0.1, 0.012), (-0.065, -0.11 + 0.11, 0.252), DARKSTEEL(), 0.002)
    for k in range(3):
        cyl(f"beacon_{k}", 0.012, 0.01, (-0.065, -0.03 + k * 0.03 - 0.0, 0.262), "z", LENS(), verts=10, bevel=0.0)
    # boom arms and the cutter drum under its guard
    for side in (-1, 1):
        slab(f"boom_{side}", [(0.13, 0.13), (0.31, 0.12), (0.39, 0.13), (0.39, 0.16), (0.31, 0.165), (0.13, 0.19)], 0.02,
             YELLOW(), x0=side * 0.166, bevel=0.004)
        cyl(f"boom_ram_{side}", 0.009, 0.14, (side * 0.125, 0.22, 0.185), "y", BRASS(), verts=8, bevel=0.0)
    arc = []
    for k in range(9):
        a = math.radians(-10 + k * 16.25)
        arc.append((0.37 - math.cos(a) * 0.105, 0.145 + math.sin(a) * 0.105))
    inner = [(0.37 - (0.37 - y) * 0.9, 0.145 + (z - 0.145) * 0.9) for y, z in reversed(arc)]
    slab("drum_guard", arc + inner, 0.3, HULL(), bevel=0.003)
    decal("guard_hazard", (0, 0.37, 0.2515), (0.24, 0.025), "+z", HAZARD())
    drum = cyl("drum", 0.062, 0.29, (0, 0.37, 0.145), "x", STEEL(), verts=18, bevel=0.004)
    for side in (-1, 1):
        cyl(f"drum_end_{side}", 0.068, 0.012, (side * 0.15, 0.37, 0.145), "x", DARKSTEEL(), verts=18, parent=drum)
    for k in range(28):   # picks in two helices
        a = k * math.tau / 7 + (math.pi if k % 2 else 0)
        x = -0.13 + (k // 2) * 0.02
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.011, radius2=0.002, depth=0.032,
                                        location=(x, 0.37 + math.sin(a) * 0.075, 0.145 + math.cos(a) * 0.075),
                                        rotation=(-a, 0, 0))
        pick = bpy.context.active_object
        pick.name = f"pick_{k}"
        bpy.ops.object.transform_apply(rotation=True)
        finish(pick, DARKSTEEL(), 0.0)
        link(pick, drum)
    set_origin(drum, (0, 0.37, 0.145))
    export("digger")


# ------------------------------------------------------------------ hauler: battery ore carrier
def hauler():
    reset()
    for sx in (-0.148, 0.148):
        for y in (-0.19, 0.0, 0.19):
            wheel(f"wheel_{sx}_{y}", sx, y, 0.05, 0.045, BRASS())
    # chassis with the battery pack, a sensor nose in front
    slab("chassis", [(-0.27, 0.055), (0.24, 0.055), (0.29, 0.09), (0.27, 0.135), (0.2, 0.15), (-0.27, 0.15)], 0.225,
         HULL(), bevel=0.008)
    for k in range(6):   # battery cooling fins along each side
        for side in (-1, 1):
            box(f"fin_{side}_{k}", (0.008, 0.022, 0.05), (side * 0.116, -0.22 + k * 0.035, 0.105), DARKSTEEL(), 0.0)
    for side in (-1, 1):
        box(f"status_{side}", (0.004, 0.16, 0.01), (side * 0.1135, 0.08, 0.135), STATUS(), 0.0)
    slab("nose_plate", [(0.2, 0.149), (0.27, 0.134), (0.276, 0.145), (0.205, 0.16)], 0.2, TRIM(), bevel=0.003)
    box("lightbar", (0.16, 0.008, 0.01), (0, 0.283, 0.113), LIGHT(), 0.0, rot=(math.radians(25), 0, 0))
    for side in (-1, 1):
        box(f"sensor_{side}", (0.03, 0.01, 0.02), (side * 0.07, 0.288, 0.09), LENS(), 0.0)
    cyl("radio", 0.016, 0.01, (0.0, 0.22, 0.158), "z", DARKSTEEL(), verts=10)
    decal("rear_hazard", (0, -0.2705, 0.1), (0.2, 0.04), "-y", HAZARD())
    # ore hold: hinged at the rear, sloped front, ribbed sides; ~0.04 m3 struck, ~0.1 t heaped
    hinge = (0, -0.25, 0.155)
    floor = box("bucket", (0.3, 0.44, 0.012), (0, -0.03, 0.162), DARKSTEEL(), 0.003)
    walls = [
        slab("hold_left", [(-0.25, 0.156), (0.19, 0.156), (0.25, 0.40), (-0.25, 0.40)], 0.012, HULL(), x0=-0.156, bevel=0.003),
        slab("hold_right", [(-0.25, 0.156), (0.19, 0.156), (0.25, 0.40), (-0.25, 0.40)], 0.012, HULL(), x0=0.156, bevel=0.003),
        slab("hold_front", [(0.185, 0.156), (0.2, 0.156), (0.255, 0.40), (0.24, 0.40)], 0.324, HULL(), bevel=0.003),
        box("hold_tail", (0.324, 0.012, 0.18), (0, -0.256, 0.252), HULL(), 0.003),
        box("hold_rim_l", (0.02, 0.5, 0.016), (-0.158, 0.0, 0.40), TRIM(), 0.003),
        box("hold_rim_r", (0.02, 0.5, 0.016), (0.158, 0.0, 0.40), TRIM(), 0.003),
        box("hold_rim_f", (0.336, 0.02, 0.016), (0, 0.248, 0.40), TRIM(), 0.003),
    ]
    for k in range(4):
        for side in (-1, 1):
            walls.append(box(f"rib_{side}_{k}", (0.012, 0.018, 0.22), (side * 0.165, -0.2 + k * 0.12, 0.285), PLATE(), 0.002))
    walls.append(decal("tail_hazard", (0, -0.2625, 0.315), (0.28, 0.05), "-y", HAZARD()))
    for w_ in walls:
        link(w_, floor)
    load = rocks_cluster("load", (0, -0.03, 0.17), (0.11, 0.17, 0.18), 22, (0.035, 0.06), 9)
    link(load, floor)
    set_origin(load, (0, -0.03, 0.168))
    set_origin(floor, hinge)
    export("hauler")


# ------------------------------------------------------------------ scout: prospector with probe drill
def scout():
    reset()
    for sx in (-0.13, 0.13):
        for y in (-0.12, 0.12):
            wheel(f"wheel_{sx}_{y}", sx, y, 0.046, 0.038, BRASS())
            box(f"arm_{sx}_{y}", (0.04, 0.09, 0.016), (sx * 0.72, y * 0.65, 0.07), DARKSTEEL(), 0.003)
    slab("body", [(-0.17, 0.065), (0.13, 0.065), (0.175, 0.1), (0.15, 0.15), (-0.12, 0.165), (-0.17, 0.15)], 0.17, HULL(),
         bevel=0.007)
    slab("top_plate", [(-0.15, 0.163), (0.1, 0.153), (0.1, 0.166), (-0.15, 0.176)], 0.15, PLATE(), bevel=0.003)
    for side in (-1, 1):
        slab(f"side_panel_{side}", [(-0.14, 0.09), (0.11, 0.09), (0.13, 0.13), (-0.14, 0.14)], 0.008, TRIM(),
             x0=side * 0.088, bevel=0.002)
        box(f"status_{side}", (0.004, 0.14, 0.008), (side * 0.0925, -0.02, 0.145), STATUS(), 0.0)
    box("lightbar", (0.12, 0.008, 0.01), (0, 0.168, 0.12), LIGHT(), 0.0, rot=(math.radians(30), 0, 0))
    for side in (-1, 1):
        cyl(f"eye_{side}", 0.012, 0.01, (side * 0.035, 0.172, 0.095), "y", LENS(), verts=12, bevel=0.0)
    # sensor mast: gamma spectrometer canister and a small antenna
    box("mast", (0.022, 0.022, 0.2), (-0.06, -0.09, 0.27), DARKSTEEL(), 0.002)
    cyl("gamma_can", 0.028, 0.09, (-0.06, -0.09, 0.385), "x", PLATE(), verts=14)
    cyl("gamma_ring", 0.03, 0.01, (-0.06 + 0.03, -0.09, 0.385), "x", LENS(), verts=14, bevel=0.0)
    cyl("antenna", 0.003, 0.14, (0.05, -0.13, 0.24), "z", STEEL(), verts=6, bevel=0.0)
    # probe drill: a yellow feed rail along the right side, the rod spins on its own axis
    box("feed_rail", (0.02, 0.27, 0.022), (0.105, 0.05, 0.155), TRIM(), 0.003)
    box("drill_head", (0.034, 0.05, 0.04), (0.105, -0.06, 0.16), HULL(), 0.004)
    rod = cyl("drill", 0.008, 0.26, (0.105, 0.1, 0.13), "y", STEEL(), verts=8, bevel=0.0)
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.013, radius2=0.0, depth=0.025, location=(0.105, 0.24, 0.13),
                                    rotation=(-math.pi / 2, 0, 0))
    bit = bpy.context.active_object
    bit.name = "drill_bit"
    bpy.ops.object.transform_apply(rotation=True)
    finish(bit, DARKSTEEL(), 0.0)
    link(bit, rod)
    set_origin(rod, (0.105, 0.1, 0.13))
    decal("rear_hazard", (0, -0.1705, 0.11), (0.14, 0.03), "-y", HAZARD())
    export("scout")


scout()
digger()
hauler()
