"""Build the three robot models in Blender and export them as .glb for the Godot replay.

    /Applications/Blender.app/Contents/MacOS/Blender -b -P godot/tools/make_robots.py

All geometry is made here from primitives (no downloaded assets). Units are metres; each robot
stands on the floor at the origin and faces +Y in Blender, which becomes -Z (forward) in Godot.
Moving parts are separate, named objects whose origin is their pivot:
  digger: "drum" (cutter drum, spins about X)      scout: "drill" (probe rod, spins about Y)
  hauler: "bucket" (tips about its rear hinge), with child "load" (the heap of rock)
"""
import math
from pathlib import Path

import bpy

OUT = Path(__file__).resolve().parents[1] / "assets" / "models"
OUT.mkdir(parents=True, exist_ok=True)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, rgb, metal=0.2, rough=0.5, emit=None):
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
        bsdf.inputs["Emission Strength"].default_value = 3.0
    return m


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


YELLOW = lambda: mat("paint_yellow", srgb("#fab219"), 0.25, 0.42)
DARK = lambda: mat("rubber", (0.02, 0.02, 0.022), 0.0, 0.85)
STEEL = lambda: mat("steel", (0.5, 0.52, 0.55), 0.9, 0.32)
GUNMETAL = lambda: mat("gunmetal", (0.06, 0.065, 0.075), 0.7, 0.4)
GLASS = lambda: mat("sensor_glass", (0.01, 0.02, 0.03), 0.4, 0.08)
ORANGE = lambda: mat("cable_orange", srgb("#e8611a"), 0.1, 0.55)
STRIPE = lambda: mat("hazard_black", (0.015, 0.015, 0.015), 0.1, 0.6)


def finish(obj, material, bevel=0.008, segs=2):
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def box(name, size, loc, material, bevel=0.008, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    finish(o, material, bevel)
    if parent:
        o.parent = parent
    return o


def cyl(name, r, depth, loc, rot, material, verts=20, bevel=0.004, parent=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(rotation=True)
    finish(o, material, bevel)
    if parent:
        o.parent = parent
    return o


def set_origin(o, point):
    """Move an object's origin to a world point without moving its mesh."""
    bpy.context.scene.cursor.location = point
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")


def wheel(name, x, y, r, w):
    t = cyl(name, r, w, (x, y, r), (0, math.pi / 2, 0), DARK(), verts=18, bevel=0.006)
    cyl(name + "_hub", r * 0.45, w * 1.05, (x, y, r), (0, math.pi / 2, 0), GUNMETAL(), verts=10, bevel=0.0)
    return t


def export(name):
    bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"), export_format="GLB", export_apply=True,
                              export_yup=True, use_selection=False)
    print("exported", name)


# ------------------------------------------------------------------ scout: wheeled prospector with probe drill
def scout():
    reset()
    for sx in (-0.14, 0.14):
        for sy in (-0.11, 0.11):
            wheel(f"wheel_{sx}_{sy}", sx, sy, 0.05, 0.04)
    box("chassis", (0.22, 0.32, 0.05), (0, 0, 0.075), GUNMETAL(), 0.006)
    box("body", (0.2, 0.26, 0.07), (0, -0.01, 0.135), YELLOW(), 0.014)
    box("battery_lid", (0.14, 0.14, 0.012), (0, -0.05, 0.175), DARK(), 0.004)
    box("sensor_head", (0.12, 0.05, 0.05), (0, 0.13, 0.15), GLASS(), 0.012)
    box("stripe_l", (0.012, 0.2, 0.072), (-0.1, -0.01, 0.135), STRIPE(), 0.0)
    box("stripe_r", (0.012, 0.2, 0.072), (0.1, -0.01, 0.135), STRIPE(), 0.0)
    cyl("antenna", 0.004, 0.16, (-0.07, -0.1, 0.25), (0, 0, 0), STEEL(), verts=6, bevel=0.0)
    box("mast", (0.035, 0.035, 0.2), (0.06, 0.08, 0.26), YELLOW(), 0.006)
    box("mast_head", (0.06, 0.07, 0.04), (0.06, 0.1, 0.35), GUNMETAL(), 0.006)
    d = cyl("drill", 0.012, 0.24, (0.06, 0.2, 0.11), (math.pi / 2, 0, 0), STEEL(), verts=8, bevel=0.0)
    set_origin(d, (0.06, 0.2, 0.11))
    export("scout")


# ------------------------------------------------------------------ digger: tracked cutter on a cable
def digger():
    reset()
    for sx in (-0.15, 0.15):
        box(f"track_{sx}", (0.075, 0.44, 0.1), (sx, 0, 0.05), DARK(), 0.03)
        for k in range(9):   # grousers
            box(f"grouser_{sx}_{k}", (0.078, 0.012, 0.012), (sx, -0.19 + k * 0.0475, 0.101), GUNMETAL(), 0.0)
        cyl(f"sprocket_{sx}", 0.035, 0.08, (sx, 0.17, 0.05), (0, math.pi / 2, 0), GUNMETAL(), verts=12)
    box("hull", (0.24, 0.36, 0.1), (0, 0.0, 0.14), YELLOW(), 0.018)
    box("deck", (0.2, 0.18, 0.05), (0, -0.07, 0.215), GUNMETAL(), 0.01)
    box("stripe", (0.245, 0.03, 0.06), (0, -0.17, 0.14), STRIPE(), 0.0)
    box("sensor_bar", (0.16, 0.03, 0.03), (0, 0.15, 0.215), GLASS(), 0.008)
    # cable reel at the back (orange cable wound on it)
    cyl("reel_flange_l", 0.075, 0.012, (-0.06, -0.12, 0.29), (0, math.pi / 2, 0), GUNMETAL(), verts=20)
    cyl("reel_flange_r", 0.075, 0.012, (0.06, -0.12, 0.29), (0, math.pi / 2, 0), GUNMETAL(), verts=20)
    cyl("reel_cable", 0.062, 0.11, (0, -0.12, 0.29), (0, math.pi / 2, 0), ORANGE(), verts=20, bevel=0.0)
    # boom and cutter drum at the front
    box("boom", (0.08, 0.2, 0.06), (0, 0.24, 0.16), YELLOW(), 0.012)
    box("boom_pivot", (0.12, 0.05, 0.07), (0, 0.15, 0.16), GUNMETAL(), 0.01)
    drum = cyl("drum", 0.07, 0.28, (0, 0.36, 0.15), (0, math.pi / 2, 0), STEEL(), verts=16, bevel=0.006)
    for k in range(24):   # cutting picks in a spiral
        a = k * 2 * math.pi / 8
        x = -0.12 + k * 0.01
        bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.012, radius2=0.0, depth=0.03,
                                        location=(x, 0.36 + math.sin(a) * 0.08, 0.15 + math.cos(a) * 0.08),
                                        rotation=(-a, 0, 0))
        pick = bpy.context.active_object
        pick.name = f"pick_{k}"
        bpy.ops.object.transform_apply(rotation=True)
        finish(pick, GUNMETAL(), 0.0)
        pick.parent = drum
        pick.matrix_parent_inverse = drum.matrix_world.inverted()
    set_origin(drum, (0, 0.36, 0.15))
    export("digger")


# ------------------------------------------------------------------ hauler: battery carrier with tipping bucket
def hauler():
    reset()
    for sx in (-0.15, 0.15):
        for sy in (-0.13, 0.13):
            wheel(f"wheel_{sx}_{sy}", sx, sy, 0.06, 0.05)
    box("chassis", (0.24, 0.4, 0.05), (0, 0, 0.085), GUNMETAL(), 0.008)
    box("battery", (0.2, 0.16, 0.06), (0, -0.02, 0.135), YELLOW(), 0.012)
    box("cab", (0.2, 0.09, 0.09), (0, 0.15, 0.155), YELLOW(), 0.016)
    box("visor", (0.16, 0.015, 0.04), (0, 0.197, 0.17), GLASS(), 0.004)
    box("stripe", (0.205, 0.02, 0.065), (0, 0.06, 0.135), STRIPE(), 0.0)
    # bucket: open tub, hinge at its rear-bottom edge
    hinge = (0, -0.18, 0.17)
    floor = box("bucket", (0.24, 0.27, 0.012), (0, -0.055, 0.172), STEEL(), 0.004)
    parts = [
        ("bucket_front", (0.24, 0.012, 0.1), (0, 0.08, 0.22)),
        ("bucket_back", (0.24, 0.012, 0.07), (0, -0.19, 0.205)),
        ("bucket_left", (0.012, 0.27, 0.1), (-0.12, -0.055, 0.22)),
        ("bucket_right", (0.012, 0.27, 0.1), (0.12, -0.055, 0.22)),
    ]
    for n, s, l in parts:
        p = box(n, s, l, STEEL(), 0.004)
        p.parent = floor
        p.matrix_parent_inverse = floor.matrix_world.inverted()
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.5, location=(0, -0.055, 0.2))
    heap = bpy.context.active_object
    heap.name = "load"
    heap.scale = (0.22, 0.25, 0.09)
    bpy.ops.object.transform_apply(scale=True)
    finish(heap, mat("rock_load", (0.25, 0.24, 0.22), 0.0, 0.95), 0.0)
    heap.parent = floor
    heap.matrix_parent_inverse = floor.matrix_world.inverted()
    set_origin(floor, hinge)
    export("hauler")


scout()
digger()
hauler()
