from pathlib import Path

import bpy

from .asset_format import MAX_ASSET, check_asset


def import_asset(context, path, mime, separate=True):
    path = Path(path)
    with path.open("rb") as stream:
        check_asset(stream.read(MAX_ASSET + 1), mime)
    if mime == "model/gltf-binary":
        previous = set(bpy.data.objects)
        if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=str(path)):
            raise ValueError("import_failed")
        objects = set(bpy.data.objects) - previous
        if separate and objects:
            collection = bpy.data.collections.new("Cormak " + path.stem[:12])
            context.scene.collection.children.link(collection)
            for obj in objects:
                collection.objects.link(obj)
                for old in tuple(obj.users_collection):
                    if old != collection:
                        old.objects.unlink(obj)
    elif mime.startswith("image/"):
        image = bpy.data.images.load(str(path), check_existing=True)
        area = next((area for area in context.screen.areas if area.type == "IMAGE_EDITOR"), None)
        if area:
            area.spaces.active.image = image
        else:
            # The image is also available from the Image Editor data-block picker.
            image.use_fake_user = True
    elif mime == "video/mp4":
        editor = context.scene.sequence_editor_create()
        frame = context.scene.frame_current
        used = {strip.channel for strip in editor.strips if strip.frame_final_end > frame}
        channel = next((number for number in range(1, 129) if number not in used), None)
        if channel is None:
            raise ValueError("no_video_channel")
        editor.strips.new_movie("Cormak Video", str(path), channel, frame)


def apply_image(context, path):
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        raise ValueError("select_mesh")
    with open(path, "rb") as stream:
        data = stream.read(MAX_ASSET + 1)
    from .asset_format import image_type
    check_asset(data, image_type(data))
    material = bpy.data.materials.new("Cormak Image")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(path, check_existing=True)
    texture.location = (-320, 260)
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    obj.data.materials.append(material)
    obj.active_material_index = len(obj.data.materials) - 1
    for face in obj.data.polygons:
        face.material_index = obj.active_material_index
