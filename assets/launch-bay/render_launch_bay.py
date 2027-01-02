"""
Render cinematic Cycles showcase views of the actual `launch-bay.glb` paired with
`vanguard-01.glb` and `kestrel-02.glb` (including aligned thruster flames and deep-space backdrop).

Outputs:
  - assets/launch-bay/renders/launch-bay-rear-vanguard.png
  - assets/launch-bay/renders/launch-bay-rear-kestrel.png
  - assets/launch-bay/renders/launch-bay-overview.png

Run:
    blender --background --python assets/launch-bay/render_launch_bay.py
"""
import math
import os
import bpy
from mathutils import Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BAY_GLB = os.path.join(REPO_ROOT, "assets", "launch-bay", "launch-bay.glb")
VANGUARD_GLB = os.path.join(REPO_ROOT, "assets", "vanguard-01", "vanguard-01.glb")
KESTREL_GLB = os.path.join(REPO_ROOT, "assets", "kestrel-02", "kestrel-02.glb")
RENDER_DIR = os.path.join(REPO_ROOT, "assets", "launch-bay", "renders")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_cycles(scene, width=1200, height=720, samples=24):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    scene.cycles.use_denoising = False  # Ubuntu apt Blender 4.0.2 has no OIDN
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25


def build_space_world(scene):
    """Deep starry space backdrop with a subtle golden-amber orbital glow ahead (-Y)
    and cool blue zenith fill so metallic surfaces gleam."""
    world = bpy.data.worlds.new("StarbreakSpaceWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.9

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")

    # Deep space gradient (very dark midnight blue -> faint orbital horizon glow)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    elems = ramp.color_ramp.elements
    elems[0].position = 0.0
    elems[0].color = (0.008, 0.014, 0.028, 1.0)
    elems[1].position = 0.55
    elems[1].color = (0.020, 0.038, 0.072, 1.0)
    e2 = elems.new(0.85)
    e2.color = (0.055, 0.088, 0.145, 1.0)

    # Procedural crisp stars using Voronoi
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 260.0
    star_ramp = nt.nodes.new("ShaderNodeValToRGB")
    star_ramp.color_ramp.elements[0].position = 0.0
    star_ramp.color_ramp.elements[0].color = (1.0, 0.96, 0.90, 1.0)
    star_ramp.color_ramp.elements[1].position = 0.038
    star_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    add = nt.nodes.new("ShaderNodeMix")
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    add.inputs[0].default_value = 0.85

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], star_ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], add.inputs[6])
    nt.links.new(star_ramp.outputs["Color"], add.inputs[7])
    nt.links.new(add.outputs[2], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_distant_golden_hub():
    """Subtle distant glowing Golden Hub planet/station orb far out in space (-Y = -420m)
    matching Version-1's iconic cinematic destination sightline."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=24.0, location=(18.0, -420.0, 32.0))
    orb = bpy.context.active_object
    orb.name = "DistantGoldenHub"
    mat = bpy.data.materials.new("GoldenHubGlow")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.72, 0.30, 1.0)
    em.inputs["Strength"].default_value = 5.5
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    orb.data.materials.append(mat)


def add_scene_lights():
    """Monumental hangar & space lighting rig:
    - Overhead indoor hangar bay strip area lights
    - Warm golden directional sunlight from space (casting crisp specular rims across bay & mech)
    - Cool cyan bounce along the outdoor catapult runway."""
    area_lights = [
        ("BayStrip_Rear", (0.0, 7.0, 19.5), (5, 0, 0), 15000, (0.90, 0.95, 1.0), 14.0, 1.2),
        ("BayStrip_Mid", (0.0, -4.0, 19.5), (0, 0, 0), 15000, (0.88, 0.94, 1.0), 14.0, 1.2),
        ("BayStrip_Mouth", (0.0, -16.0, 19.5), (-10, 0, 0), 13000, (0.78, 0.92, 1.0), 14.0, 1.2),
        ("MechHeroKey", (7.5, 4.5, 8.5), (55, 0, 118), 5800, (1.0, 0.88, 0.72), 4.0, 3.0),
        ("MechCyanRim", (-5.5, -10.5, 6.0), (-68, 0, -28), 5200, (0.28, 0.86, 1.0), 4.5, 3.0),
        ("RunwayOverviewFill", (48.0, -65.0, 62.0), (40, 0, 48), 260000, (0.80, 0.90, 1.0), 38.0, 38.0),
        ("StationHullKey", (62.0, 26.0, 48.0), (52, 0, 115), 220000, (1.0, 0.90, 0.78), 32.0, 24.0),
    ]
    for name, loc, rot_deg, energy, color, sx, sy in area_lights:
        ld = bpy.data.lights.new(name=name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        lo = bpy.data.objects.new(name=name, object_data=ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.scene.collection.objects.link(lo)

    # Space Sun key light (warm golden rim from the Golden Hub direction)
    sun_d = bpy.data.lights.new(name="SpaceSun", type="SUN")
    sun_d.energy = 3.2
    sun_d.color = (1.0, 0.88, 0.70)
    sun_d.angle = math.radians(1.5)
    sun_o = bpy.data.objects.new(name="SpaceSun", object_data=sun_d)
    sun_o.rotation_euler = (math.radians(68), math.radians(12), math.radians(-22))
    bpy.context.scene.collection.objects.link(sun_o)


def make_plasma_flame_mat(name, core_color, edge_color, strength=18.0, alpha_power=1.6):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    pwr = nt.nodes.new("ShaderNodeMath")
    pwr.operation = "POWER"
    pwr.inputs[1].default_value = alpha_power

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    grad = nt.nodes.new("ShaderNodeValToRGB")
    grad.color_ramp.elements[0].position = 0.0
    grad.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    grad.color_ramp.elements[1].position = 0.85
    grad.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mult = nt.nodes.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"

    col_mix = nt.nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    col_mix.inputs[6].default_value = (*edge_color, 1.0)
    col_mix.inputs[7].default_value = (*core_color, 1.0)

    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], pwr.inputs[0])
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], grad.inputs["Fac"])
    nt.links.new(pwr.outputs["Value"], mult.inputs[0])
    nt.links.new(grad.outputs["Color"], mult.inputs[1])
    nt.links.new(mult.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(pwr.outputs["Value"], col_mix.inputs[0])
    nt.links.new(col_mix.outputs[2], em.inputs["Color"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def attach_flame(name, origin, direction, radius, length, core_mat, outer_mat):
    d = Vector(direction).normalized()
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d)
    for suffix, r_scale, l_scale, mat in (("Outer", 1.0, 1.0, outer_mat), ("Core", 0.50, 0.65, core_mat)):
        r = radius * r_scale
        l = length * l_scale
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=r, radius2=r * 0.04, depth=l, end_fill_type="NOTHING")
        cone = bpy.context.active_object
        cone.name = f"{name}_{suffix}"
        cone.location = origin + d * (l * 0.5 - 0.03)
        cone.rotation_mode = "QUATERNION"
        cone.rotation_quaternion = quat
        cone.data.materials.append(mat)


def look_at(cam_obj, target_vec):
    direction = Vector(target_vec) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_with_mech(mech_glb, mech_label, thruster_specs, shots):
    clear_scene()
    scene = bpy.context.scene
    setup_cycles(scene, width=1200, height=720, samples=24)
    build_space_world(scene)
    add_distant_golden_hub()
    add_scene_lights()

    # Import modular Launch Bay + Mecha
    bpy.ops.import_scene.gltf(filepath=BAY_GLB)
    bpy.ops.import_scene.gltf(filepath=mech_glb)
    bpy.context.view_layer.update()

    # Attach aligned plasma flames
    core_mat = make_plasma_flame_mat(f"{mech_label}_Core", (0.88, 0.98, 1.0), (0.18, 0.84, 1.0), 18.0, 1.3)
    outer_mat = make_plasma_flame_mat(f"{mech_label}_Outer", (0.18, 0.78, 1.0), (0.04, 0.28, 0.92), 9.5, 2.2)
    for node_name, direction, radius, length in thruster_specs:
        node = bpy.data.objects.get(node_name)
        if node is not None:
            attach_flame(f"{mech_label}_{node_name}", node.matrix_world.translation.copy(), direction, radius, length, core_mat, outer_mat)

    cam_data = bpy.data.cameras.new("BayCam")
    cam_data.clip_end = 1000.0
    cam_obj = bpy.data.objects.new("BayCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    os.makedirs(RENDER_DIR, exist_ok=True)
    for shot_name, cam_loc, target, lens, out_file in shots:
        cam_obj.location = Vector(cam_loc)
        cam_data.lens = lens
        look_at(cam_obj, target)
        out_path = os.path.join(RENDER_DIR, out_file)
        scene.render.filepath = out_path
        print(f"[LaunchBayRender] {mech_label} / {shot_name} -> {out_path}")
        bpy.ops.render.render(write_still=True)


def main():
    v_dir = (0.0, 0.93, -0.37)
    render_with_mech(
        VANGUARD_GLB,
        "Vanguard-01",
        [
            ("Thruster_L", v_dir, 0.135, 1.35),
            ("Thruster_R", v_dir, 0.135, 1.35),
        ],
        [
            # 1. Heroic Version-1 rear 3/4 launch angle: mech ~half size in grand bay, long 168m runway & 4 spaced rings!
            ("rear_launch", (-7.6, 13.5, 5.2), (1.2, -38.0, 5.6), 26.0, "launch-bay-rear-vanguard.png"),
            # 2. Architectural detail shot: LaunchSled + blast deflector + pipes + warm control room + first coil gate!
            ("closeup_detail", (-8.8, 7.2, 4.4), (5.5, -12.0, 5.0), 32.0, "launch-bay-closeup-detail.png"),
            # 3. High 3/4 architectural overview showing sculpted station hull -> 146m outdoor runway -> 4 widely spaced rings
            ("overview", (94.0, 28.0, 58.0), (0.0, -72.0, 8.0), 25.0, "launch-bay-overview.png"),
        ],
    )

    k_main = (0.0, 0.92, -0.39)
    k_calf = (0.0, 0.84, -0.54)
    render_with_mech(
        KESTREL_GLB,
        "Kestrel-02",
        [
            ("Thruster_L", k_main, 0.130, 1.40),
            ("Thruster_R", k_main, 0.130, 1.40),
            ("CalfJet_L", k_calf, 0.080, 0.72),
            ("CalfJet_R", k_calf, 0.080, 0.72),
        ],
        [
            ("rear_launch", (-7.8, 13.8, 5.5), (1.2, -38.0, 5.8), 26.0, "launch-bay-rear-kestrel.png"),
        ],
    )
    print("[LaunchBayRender] DONE!")


if __name__ == "__main__":
    main()
