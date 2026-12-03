"""Run inside Blender after the official CLI installs the ZIP."""
import importlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import addon_utils
import bpy

repo = sys.argv[sys.argv.index("--") + 1]
module = f"bl_ext.{repo}.cormak_ai_3d_studio"
args = sys.argv[sys.argv.index("--") + 1:]
plugin = addon_utils.enable(module)
assert plugin is not None, module
assert bpy.app.timers.is_registered(plugin.timer)
assert plugin.runtime.process is None
assert plugin.CormakPanel.bl_category == "Cormak"
assert bpy.types.Panel.bl_rna_get_subclass_py("CORMAK_PT_studio") is plugin.CormakPanel
assert plugin.runtime.submit("sync") is False, "Offline setting must prevent subprocess creation"
assert plugin.runtime.error == "online_access_disabled"
helper = importlib.import_module(module + ".importers")
assert plugin.runtime.process is None

with TemporaryDirectory(prefix="blender-cormak-smoke-") as folder:
    root = Path(folder)
    glb = root / "fixture.glb"
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6)
    assert bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True) == {"FINISHED"}
    old = set(bpy.data.objects)
    helper.import_asset(bpy.context, glb, "model/gltf-binary")
    imported = set(bpy.data.objects) - old
    assert len(imported) == 1
    obj = next(iter(imported))
    assert obj.users_collection[0].name.startswith("Cormak ")
    png = root / "fixture.png"
    image = bpy.data.images.new("Fixture", 16, 16)
    image.filepath_raw, image.file_format = str(png), "PNG"
    image.save()
    bpy.context.view_layer.objects.active = obj
    helper.import_asset(bpy.context, png, "image/png")
    helper.apply_image(bpy.context, str(png))
    normal = obj.active_material
    assert normal is not None and normal.node_tree is not None
    assert bpy.ops.cormak.mark_asset() == {"FINISHED"}
    assert obj.asset_data is not None
    assert any(link.from_node.type == "TEX_IMAGE" for link in normal.node_tree.links)
    if len(args) > 1:
        helper.import_asset(bpy.context, args[1], "video/mp4")
        assert len(bpy.context.scene.sequence_editor.strips) == 1
        print("CORMAK: MP4 inserted into the Video Sequencer")
    print("CORMAK: ZIP installed, GLB imported, image loaded, base color applied")

addon_utils.disable(module)
assert not bpy.app.timers.is_registered(plugin.timer)
assert plugin.runtime.process is None
assert not hasattr(bpy.types.WindowManager, "cormak_studio")
print("CORMAK: offline mode, registration, imports and cleanup passed", bpy.app.version_string)
