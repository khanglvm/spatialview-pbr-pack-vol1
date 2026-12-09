#!/usr/bin/env python3
"""
Blender 5.2 LTS Cycles Metal Studio Shader-Ball Renderer & GLB Exporter
for SpatialView PBR E-Commerce Material & Lighting Pack Vol 1.

Renders 8x 1024x1024 Cycles Metal shader-ball studio previews using our
own studio-softbox-neutral.hdr dome, and exports a clean studio material orb
base mesh for KHR_materials_variants GLB packaging.
"""

import math
import os
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path("/Volumes/Data/projects/personal/spatialview-pbr-pack-vol1")
MATERIALS_DIR = ROOT / "materials"
HDRI_PATH = ROOT / "hdri" / "studio-softbox-neutral.hdr"
PROOF_DIR = ROOT / "proof"
SHOWCASE_PREVIEWS = ROOT / "showcase" / "public" / "previews"

MATERIALS = [
    ("01-boucle-cream", "Boucle Cream", 2.0, 1.0, 0.30, (0.95, 0.92, 0.86, 1.0)),
    ("02-warm-walnut", "Warm Walnut", 1.5, 0.85, 0.0, (1.0, 1.0, 1.0, 1.0)),
    ("03-natural-oak", "Natural Oak", 1.5, 0.85, 0.0, (1.0, 1.0, 1.0, 1.0)),
    ("04-honed-travertine", "Honed Travertine", 1.5, 1.0, 0.0, (1.0, 1.0, 1.0, 1.0)),
    ("05-slate-charcoal-linen", "Slate Charcoal Linen", 2.0, 0.95, 0.22, (0.36, 0.41, 0.49, 1.0)),
    ("06-brushed-champagne-brass", "Brushed Champagne Brass", 1.5, 0.75, 0.0, (1.0, 1.0, 1.0, 1.0)),
    ("07-matte-ceramic-sand", "Matte Ceramic Sand", 1.5, 0.85, 0.0, (1.0, 1.0, 1.0, 1.0)),
    ("08-forest-velvet", "Forest Velvet", 1.8, 0.90, 0.55, (0.28, 0.64, 0.48, 1.0)),
]


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_cycles_metal(scene):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.refresh_devices()
    for dev in prefs.devices:
        dev.use = (dev.type == "METAL")
    scene.cycles.device = "GPU"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 2

    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    # Filmic / AgX balanced studio tone mapping
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.15


def setup_world_hdri(scene):
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg_lit = nt.nodes.new("ShaderNodeBackground")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-20.0))

    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(HDRI_PATH))
    bg_lit.inputs["Strength"].default_value = 1.25

    # Camera background: clean dark studio slate #121620
    bg_cam.inputs["Color"].default_value = (0.013, 0.016, 0.025, 1.0)
    bg_cam.inputs["Strength"].default_value = 1.0

    nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg_lit.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_lit.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def build_studio_stage(scene):
    # Subtle matte dark studio pedestal floor to catch natural grounded contact shadow
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"

    mat_floor = bpy.data.materials.new("StudioFloorMat")
    mat_floor.use_nodes = True
    nt = mat_floor.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.008, 0.010, 0.016, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.14
    floor.data.materials.append(mat_floor)

    # Subtle machined matte anodized base ring under the material orb
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.46, depth=0.075, location=(0.0, 0.0, 0.0375))
    ring = bpy.context.active_object
    ring.name = "OrbStand"
    bpy.ops.object.shade_smooth()
    bev = ring.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.014
    bev.segments = 4

    mat_ring = bpy.data.materials.new("AnodizedStandMat")
    mat_ring.use_nodes = True
    bsdf_r = mat_ring.node_tree.nodes.get("Principled BSDF")
    bsdf_r.inputs["Base Color"].default_value = (0.04, 0.045, 0.058, 1.0)
    bsdf_r.inputs["Metallic"].default_value = 0.85
    bsdf_r.inputs["Roughness"].default_value = 0.38
    ring.data.materials.append(mat_ring)

    # Primary sculpted studio material orb (radius 0.80 m resting cleanly on the stand)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=0.80, location=(0.0, 0.0, 0.84))
    orb = bpy.context.active_object
    orb.name = "MaterialOrb"
    bpy.ops.object.shade_smooth()

    # Camera framed cleanly with balanced studio breathing room for 1:1 swatch
    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.lens = 68.0
    cam_data.dof.use_dof = False
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -3.95, 1.62)
    direction = Vector((0.0, 0.0, 0.78)) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    # Subtle architectural studio key accent light for crisp fabric/wood micro-relief
    key_data = bpy.data.lights.new("StudioKeyArea", type="AREA")
    key_data.shape = "RECTANGLE"
    key_data.size = 2.2
    key_data.size_y = 2.8
    key_data.energy = 85.0
    key_data.color = (1.0, 0.985, 0.96)
    key_obj = bpy.data.objects.new("StudioKeyArea", key_data)
    scene.collection.objects.link(key_obj)
    key_obj.location = (-2.6, -2.2, 2.6)
    key_obj.rotation_euler = (Vector((0.0, 0.0, 0.84)) - key_obj.location).to_track_quat("-Z", "Y").to_euler()

    # Subtle crisp rim light so dark materials (velvet/charcoal linen) separate cleanly
    rim_data = bpy.data.lights.new("StudioRimArea", type="AREA")
    rim_data.shape = "RECTANGLE"
    rim_data.size = 1.6
    rim_data.size_y = 2.4
    rim_data.energy = 65.0
    rim_data.color = (0.94, 0.97, 1.0)
    rim_obj = bpy.data.objects.new("StudioRimArea", rim_data)
    scene.collection.objects.link(rim_obj)
    rim_obj.location = (2.2, 2.3, 2.1)
    rim_obj.rotation_euler = (Vector((0.0, 0.0, 0.84)) - rim_obj.location).to_track_quat("-Z", "Y").to_euler()

    return orb, ring, floor


def build_pbr_material(slug: str, label: str, uv_scale: float, normal_strength: float, sheen_weight: float, sheen_tint: tuple):
    mat_dir = MATERIALS_DIR / slug
    mat = bpy.data.materials.new(label)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (uv_scale * 2.0, uv_scale, 1.0)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

    # Albedo
    tex_albedo = nt.nodes.new("ShaderNodeTexImage")
    tex_albedo.image = bpy.data.images.load(str(mat_dir / "albedo.png"))
    tex_albedo.image.colorspace_settings.name = "sRGB"
    nt.links.new(mapping.outputs["Vector"], tex_albedo.inputs["Vector"])

    # AO multiply into Base Color for Cycles preview depth
    tex_ao = nt.nodes.new("ShaderNodeTexImage")
    tex_ao.image = bpy.data.images.load(str(mat_dir / "ao.png"))
    tex_ao.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mapping.outputs["Vector"], tex_ao.inputs["Vector"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.45
    nt.links.new(tex_albedo.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(tex_ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness
    tex_rough = nt.nodes.new("ShaderNodeTexImage")
    tex_rough.image = bpy.data.images.load(str(mat_dir / "roughness.png"))
    tex_rough.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mapping.outputs["Vector"], tex_rough.inputs["Vector"])
    nt.links.new(tex_rough.outputs["Color"], bsdf.inputs["Roughness"])

    # Metallic
    tex_metal = nt.nodes.new("ShaderNodeTexImage")
    tex_metal.image = bpy.data.images.load(str(mat_dir / "metallic.png"))
    tex_metal.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mapping.outputs["Vector"], tex_metal.inputs["Vector"])
    nt.links.new(tex_metal.outputs["Color"], bsdf.inputs["Metallic"])

    # Normal (OpenGL +Y tangent space)
    tex_norm = nt.nodes.new("ShaderNodeTexImage")
    tex_norm.image = bpy.data.images.load(str(mat_dir / "normal.png"))
    tex_norm.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mapping.outputs["Vector"], tex_norm.inputs["Vector"])

    norm_map = nt.nodes.new("ShaderNodeNormalMap")
    norm_map.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_norm.outputs["Color"], norm_map.inputs["Color"])
    nt.links.new(norm_map.outputs["Normal"], bsdf.inputs["Normal"])

    # Subtle fabric sheen for boucle, linen, velvet
    if sheen_weight > 0.0 and "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen_weight
        if "Sheen Roughness" in bsdf.inputs:
            bsdf.inputs["Sheen Roughness"].default_value = 0.55
        if "Sheen Tint" in bsdf.inputs:
            bsdf.inputs["Sheen Tint"].default_value = sheen_tint

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def main():
    t0 = time.time()
    SHOWCASE_PREVIEWS.mkdir(parents=True, exist_ok=True)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)

    clear_scene()
    scene = bpy.context.scene
    setup_cycles_metal(scene)
    setup_world_hdri(scene)
    orb, ring, floor = build_studio_stage(scene)

    for slug, label, uv_scale, norm_str, sheen, sheen_tint in MATERIALS:
        mt0 = time.time()
        mat = build_pbr_material(slug, label, uv_scale, norm_str, sheen, sheen_tint)
        orb.data.materials.clear()
        orb.data.materials.append(mat)

        out_png = PROOF_DIR / f"render-{slug}.png"
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        print(f"Rendered {slug} in {time.time() - mt0:.1f}s -> {out_png}")

    # Export clean base shader orb mesh (just orb + stand, centered at origin, 1 unit = 0.25m studio orb)
    bpy.ops.object.select_all(action="DESELECT")
    orb.select_set(True)
    ring.select_set(True)
    bpy.context.view_layer.objects.active = orb

    # Scale orb + stand cleanly to realistic tabletop 24 cm diameter for AR Quick Look & WebGL preview
    for obj in (orb, ring):
        obj.scale = (0.15, 0.15, 0.15)
        obj.location = (obj.location.x * 0.15, obj.location.y * 0.15, obj.location.z * 0.15)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Set clean single default material on orb before base GLB export (KHR_materials_variants built in post-step)
    base_glb = PROOF_DIR / "orb-base.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(base_glb),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="PLACEHOLDER",
    )
    print(f"Exported clean base orb GLB -> {base_glb} | Total Blender time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
