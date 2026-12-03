"""Capture an actual offline Blender interface with a locally authored GLB."""
import os
from pathlib import Path

import bpy
from mathutils import Euler

out = Path(os.environ["CORMAK_CAPTURE_PATH"])
out.mkdir(parents=True, exist_ok=True)

for obj in tuple(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def mesh(name, radius, depth, z, color):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=depth, location=(0, 0, z))
    obj = bpy.context.object
    obj.name = name
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    obj.data.materials.append(material)
    bevel = obj.modifiers.new("Soft edge", "BEVEL")
    bevel.width = 0.065
    bevel.segments = 3
    obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return obj


body = mesh("Cormak fixture · amber bottle", 0.88, 1.9, 0, (0.39, 0.125, 0.032, 1))
cap = mesh("Cormak fixture · gilt cap", 0.51, 0.57, 1.17, (0.71, 0.48, 0.18, 1))
ring = mesh("Cormak fixture · neck", 0.54, 0.13, 0.95, (0.25, 0.22, 0.19, 1))
for primitive in (body, cap, ring):
    primitive.select_set(True)

bpy.ops.export_scene.gltf(filepath=str(out / "amber-bottle.glb"), export_format="GLB", use_selection=True)


def prepare():
    print("CORMAK: preparing graphical workspace", flush=True)
    window = bpy.context.window_manager.windows[0]
    area = next(area for area in window.screen.areas if area.type == "VIEW_3D")
    viewport = area.spaces.active
    viewport.show_region_ui = True
    viewport.overlay.show_floor = False
    viewport.overlay.show_axis_x = False
    viewport.overlay.show_axis_y = False
    viewport.shading.color_type = "MATERIAL"
    viewport.shading.show_cavity = True
    viewport.region_3d.view_distance = 5.8
    viewport.region_3d.view_location = (0, 0, 0.18)
    viewport.region_3d.view_rotation = Euler((1.19, 0, 0.60), "XYZ").to_quaternion()
    area.tag_redraw()
    bpy.app.timers.register(select_sidebar, first_interval=1.0)
    return None


def select_sidebar():
    window = bpy.context.window_manager.windows[0]
    area = next(area for area in window.screen.areas if area.type == "VIEW_3D")
    sidebar = next(region for region in area.regions if region.type == "UI")
    with bpy.context.temp_override(window=window, area=area, region=sidebar):
        sidebar.active_panel_category = "Cormak"
        area.tag_redraw()
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    bpy.app.timers.register(capture, first_interval=1.0)
    return None


def capture():
    try:
        window = bpy.context.window_manager.windows[0]
        area = next(area for area in window.screen.areas if area.type == "VIEW_3D")
        sidebar = next(region for region in area.regions if region.type == "UI")
        with bpy.context.temp_override(window=window, area=area, region=sidebar):
            print("CORMAK: active sidebar", sidebar.active_panel_category, flush=True)
            assert sidebar.active_panel_category == "Cormak"
            screenshot = out / "blender-cormak-workspace.png"
            result = bpy.ops.screen.screenshot(filepath=str(screenshot))
            print("CORMAK: capture result", result, flush=True)
    finally:
        bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(prepare, first_interval=1.5)
