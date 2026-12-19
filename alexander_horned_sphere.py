"""Animate a finite-stage model of Alexander's horned sphere in Blender 4.3+.

Open in Blender's Scripting workspace and click Run Script. The script creates
and activates a separate scene. It leaves PNG rendering to Blender.

Headless:
    blender -b --python alexander_horned_sphere.py -- --layers 3 --quality high --save horned_sphere.blend
    blender -b horned_sphere.blend -a
"""
import argparse
from math import cos, pi, sin
from pathlib import Path
import sys

import bpy
from mathutils import Vector

LAYERS = 3                 # 1–4 generations of horns
SURFACE_QUALITY = "high"   # preview, standard, or high
SMOOTH_SHADING = True     # False exposes the remeshed polygon faces
FPS = 24
SECONDS_PER_GENERATION = 2.5
RESOLUTION = (1200, 1200)
TRANSPARENT = True
OUTPUT = "//horned_frames/frame_"

SHRINK = 0.46
BODY_RADIUS = 1.0
ROOT_RADIUS = 0.65

# Path segments, bevel resolution, remesh voxel size, smoothing passes.
QUALITY_PRESETS = {
    "preview": (80, 6, 0.012, 3),
    "standard": (120, 9, 0.010, 6),
    "high": (180, 14, 0.008, 10),
}


def ease(t):
    return t * t * (3 - 2 * t)


def make_material():
    mat = bpy.data.materials.new("Glazed jade")
    mat.diffuse_color = (0.05, 0.44, 0.39, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = 0.29
    shader.inputs["Metallic"].default_value = 0.17
    return mat


def horn_path(center_y, z, scale, side, lane_offset, root, segments, thickness):
    """Two opposite paths wind around a common axis and leave two free tips."""
    turn_start = 0.30 if root else 0.34
    for i in range(segments + 1):
        t = i / segments
        lead = ease(min(t / turn_start, 1))
        turn = max((t - turn_start) / (1 - turn_start), 0)
        # A full turn produces two crossings with opposite depth ordering.
        angle = 2 * pi * ease(turn)
        radius = scale * (ROOT_RADIUS * (1 - (1 - SHRINK) * ease(turn))
                          + (0.20 * sin(pi * lead / 2) * (1 - ease(turn))
                             if root else 0))
        x = side * radius * cos(angle)
        y = center_y + lane_offset * lead + side * radius * sin(angle)
        height = z + scale * (1.75 if root else 1.48) * t
        tube_radius = thickness * scale * (0.19 - 0.085 * ease(t))
        yield (x, y, height, 1), tube_radius


def add_horn(collection, name, path, start, end, bevel_resolution):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 1
    curve.bevel_resolution = bevel_resolution
    curve.use_fill_caps = True
    curve.bevel_factor_mapping_end = "SPLINE"
    spline = curve.splines.new("POLY")
    spline.use_smooth = True
    spline.points.add(len(path) - 1)
    for point, (co, radius) in zip(spline.points, path):
        point.co = co
        point.radius = radius
    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    for frame, fraction, hidden in ((start - 1, 0, True), (start, 0, True),
                                    (start + 1, 0.005, False), (end, 1, False)):
        curve.bevel_factor_end = fraction
        curve.keyframe_insert("bevel_factor_end", frame=frame)
        obj.hide_render = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_viewport", frame=frame)


def make_surface(scene, parts, material, voxel_size, smoothing_passes):
    """Fuse the overlapping tube roots and forks into a single smooth mesh."""
    mesh = bpy.data.meshes.new("Horned sphere surface")
    surface = bpy.data.objects.new("Alexander's horned sphere", mesh)
    scene.collection.objects.link(surface)
    mesh.materials.append(material)
    group = bpy.data.node_groups.new("Join sphere and growing horns", "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    collection = group.nodes.new("GeometryNodeCollectionInfo")
    collection.inputs["Collection"].default_value = parts
    realize = group.nodes.new("GeometryNodeRealizeInstances")
    output = group.nodes.new("NodeGroupOutput")
    group.links.new(collection.outputs["Instances"], realize.inputs["Geometry"])
    group.links.new(realize.outputs["Geometry"], output.inputs["Geometry"])
    modifier = surface.modifiers.new("Animated horn geometry", "NODES")
    modifier.node_group = group
    weld = surface.modifiers.new("Fuse the horn bases and forks", "REMESH")
    weld.mode = "VOXEL"
    weld.voxel_size = voxel_size
    weld.use_smooth_shade = SMOOTH_SHADING
    smooth = surface.modifiers.new("Smooth the surface", "SMOOTH")
    smooth.factor = 0.75
    smooth.iterations = smoothing_passes
    return surface


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def studio(scene):
    scene.world = bpy.data.worlds.new("Horned sphere studio")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.16, 0.20, 0.24, 1)
    background.inputs["Strength"].default_value = 0.35
    target = (0, 0, 1.1)
    for name, position, energy, size, color in (
        ("Key", (3, -4, 6), 650, 4.0, (0.84, 0.94, 1.0)),
        ("Fill", (-4, -3, 2), 340, 4.5, (0.62, 0.79, 1.0)),
        ("Rim", (1, 4, 5), 900, 3.0, (1.0, 0.78, 0.54)),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy, data.shape, data.size, data.color = energy, "DISK", size, color
        light = bpy.data.objects.new(name, data)
        scene.collection.objects.link(light)
        light.location = position
        aim(light, target)

    data = bpy.data.cameras.new("Orbit camera")
    camera = bpy.data.objects.new("Orbit camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.type = "ORTHO"
    for i in range(17):
        t = i / 16
        angle = -1.30 + 1.35 * t
        camera.location = (7 * cos(angle), 7 * sin(angle), 3.45)
        aim(camera, (0, 0, 0.25 + 0.94 * ease(min(2 * t, 1))))
        data.ortho_scale = 3.3 + 2.35 * ease(min(2 * t, 1))
        frame = round(1 + (scene.frame_end - 1) * t)
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)
        data.keyframe_insert("ortho_scale", frame=frame)


def build(layers=LAYERS, quality=SURFACE_QUALITY):
    if layers not in range(1, 5):
        raise ValueError("LAYERS must be an integer from 1 to 4.")
    if quality not in QUALITY_PRESETS:
        raise ValueError(f"SURFACE_QUALITY must be one of {', '.join(QUALITY_PRESETS)}.")
    segments, bevel_resolution, voxel_size, smoothing_passes = QUALITY_PRESETS[quality]
    # Keep enough voxels across the thinnest tips as the layers get smaller.
    voxel_size = min(voxel_size, 0.050 * SHRINK ** (layers - 1))
    scene = bpy.data.scenes.new("Alexander's horned sphere")
    bpy.context.window.scene = scene
    # Blender 5.0 renamed the Eevee engine identifier.
    if bpy.app.version >= (5, 0, 0):
        scene.render.engine = "BLENDER_EEVEE"
    else:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    eevee = getattr(scene, "eevee", None)
    if eevee is not None and hasattr(eevee, "taa_render_samples"):
        eevee.taa_render_samples = 32
    scene.render.fps = FPS
    scene.render.resolution_x, scene.render.resolution_y = RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = TRANSPARENT
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if TRANSPARENT else "RGB"
    scene.render.filepath = OUTPUT
    duration = round(FPS * SECONDS_PER_GENERATION)
    scene.frame_end = FPS + layers * duration + 2 * FPS

    material = make_material()
    # This collection is referenced by Geometry Nodes only. Its component meshes
    # and tubes are not drawn separately in the scene.
    parts = bpy.data.collections.new("Sphere and horn sources")
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=BODY_RADIUS)
    body = bpy.context.object
    body.name = "Starting sphere"
    parts.objects.link(body)
    for collection in list(body.users_collection):
        if collection != parts:
            collection.objects.unlink(body)
    body.data.materials.append(material)

    # Each completed pair produces two new pairs. Each daughter pair contains
    # one horn from each of the preceding pair's tips.
    pairs = [(0.0, 0.60, 1.0, 0.0)]
    for generation in range(layers):
        root = generation == 0
        # Thin the last layer to keep the smallest interlacing horns apart.
        thickness = 0.72 if generation == 3 else 1.0
        start = FPS + generation * duration
        end = start + duration - 1
        scene.timeline_markers.new(f"Generation {generation + 1}", frame=start)
        next_pairs = []
        for index, (y, z, scale, offset) in enumerate(pairs):
            for side in (-1, 1):
                name = f"Horn {generation + 1}.{index + 1} {'A' if side < 0 else 'B'}"
                path = list(horn_path(y, z, scale, side, offset, root, segments, thickness))
                add_horn(parts, name, path, start, end, bevel_resolution)
            tip_z = z + scale * (1.75 if root else 1.48)
            for direction in (-1, 1):
                next_pairs.append((y + offset, tip_z - 0.028 * scale,
                                   scale * SHRINK, direction * 0.58 * scale))
        pairs = next_pairs

    surface = make_surface(scene, parts, material, voxel_size, smoothing_passes)
    studio(scene)
    scene.frame_set(1)
    bpy.context.view_layer.objects.active = surface
    surface.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
    return scene


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path, help="Save the scene as a .blend file")
    parser.add_argument("--layers", type=int, choices=range(1, 5), default=LAYERS)
    parser.add_argument("--quality", choices=QUALITY_PRESETS, default=SURFACE_QUALITY)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build(args.layers, args.quality)
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.expanduser().resolve()))


if __name__ == "__main__":
    main()
