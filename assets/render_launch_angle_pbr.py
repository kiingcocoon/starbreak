"""
Render launch-platform-angle PBR reflection & thruster-alignment showcase views
for Vanguard-01 and Kestrel-02 directly from their exported GLB assets.

Run:
    blender --background --python assets/render_launch_angle_pbr.py
"""
import math
import os
import bpy
from mathutils import Vector, Euler

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_cycles(scene, width=1120, height=700, samples=24):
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
    scene.view_settings.exposure = 0.15


def build_hangar_world(scene):
    """Dark space-hangar environment with crisp studio/hangar reflection bands
    so metallic PBR surfaces show strong, readable specular highlights."""
    world = bpy.data.worlds.new("LaunchHangarWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.85

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")

    # Vertical gradient: dark floor reflection -> deep hangar blue -> bright overhead strip reflection
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    elems = ramp.color_ramp.elements
    elems[0].position = 0.0
    elems[0].color = (0.015, 0.022, 0.038, 1.0)
    elems[1].position = 0.48
    elems[1].color = (0.04, 0.07, 0.13, 1.0)
    e2 = elems.new(0.62)
    e2.color = (0.14, 0.22, 0.34, 1.0)
    e3 = elems.new(0.78)
    e3.color = (0.45, 0.62, 0.85, 1.0)
    e4 = elems.new(0.92)
    e4.color = (0.95, 0.96, 1.0, 1.0)

    map_z = nt.nodes.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = -0.3
    map_z.inputs["From Max"].default_value = 1.0

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], map_z.inputs["Value"])
    nt.links.new(map_z.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def make_emissive_mat(name, color, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_metal_mat(name, color, metallic=0.85, roughness=0.22):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def build_launch_deck_env():
    """Version-1 inspired indoor-to-space launch bay:
    - Clean dark-steel arched hangar ribs (NO side mechanical arms)
    - Low-profile sliding catapult platform/sled directly under the mech's feet
    - Extended outward catapult runway stretching far into space (-Y)
    - Twin glowing cyan magnetic rails + 3 concentric cyan energy rings ahead."""
    deck_mat = make_metal_mat("DeckTitanium", (0.042, 0.048, 0.062), metallic=0.84, roughness=0.25)
    rib_mat = make_metal_mat("HangarSteel", (0.055, 0.062, 0.078), metallic=0.88, roughness=0.30)
    sled_mat = make_metal_mat("SledArmor", (0.095, 0.105, 0.125), metallic=0.90, roughness=0.24)
    rail_trim = make_metal_mat("RailSteel", (0.14, 0.16, 0.19), metallic=0.92, roughness=0.20)
    rail_cyan = make_emissive_mat("CatapultRailCyan", (0.12, 0.85, 1.0), 14.0)
    amber_warn = make_emissive_mat("HazardAmber", (1.0, 0.45, 0.08), 6.0)
    ring_cyan = make_emissive_mat("GateRingCyan", (0.15, 0.84, 1.0), 18.0)
    strip_mat = make_emissive_mat("HangarStripLight", (0.88, 0.94, 1.0), 10.0)

    # 1. Indoor hangar floor (Y = +12 to -12) + extended outward runway deck (Y = -12 to -58)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, -0.18))
    indoor_floor = bpy.context.active_object
    indoor_floor.name = "HangarFloor"
    indoor_floor.scale = (18.0, 26.0, 0.30)
    indoor_floor.data.materials.append(deck_mat)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -35.0, -0.18))
    runway_deck = bpy.context.active_object
    runway_deck.name = "ExtendedRunwayDeck"
    runway_deck.scale = (7.6, 48.0, 0.30)
    runway_deck.data.materials.append(deck_mat)

    # Raised armored runway side curbs (clean, no mechanical arms)
    for sx in (-4.1, 4.1):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, -35.0, 0.12))
        curb = bpy.context.active_object
        curb.scale = (0.65, 48.0, 0.55)
        curb.data.materials.append(rib_mat)

    # 2. Low-profile sliding catapult platform / sled directly underneath the mech's feet
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, -0.01))
    sled = bpy.context.active_object
    sled.name = "LaunchSled"
    sled.scale = (3.5, 3.4, 0.16)
    sled.data.materials.append(sled_mat)

    # Sled side bumper rails & amber edge markers
    for sx in (-1.82, 1.82):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.0, 0.06))
        bumper = bpy.context.active_object
        bumper.scale = (0.22, 3.6, 0.22)
        bumper.data.materials.append(rail_trim)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.0, 0.175))
        warn = bpy.context.active_object
        warn.scale = (0.06, 2.8, 0.025)
        warn.data.materials.append(amber_warn)

    # 3. Twin glowing cyan magnetic catapult rails running the entire extended runway (+8 to -58)
    for sx in (-1.55, 1.55):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, -25.0, 0.0))
        bar = bpy.context.active_object
        bar.scale = (0.26, 66.0, 0.09)
        bar.data.materials.append(rail_trim)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx * 0.90, -25.0, 0.055))
        glow = bpy.context.active_object
        glow.scale = (0.07, 66.0, 0.03)
        glow.data.materials.append(rail_cyan)

    # Repeating glowing deck chevron / distance bars along extended runway
    for ry in (-8.0, -14.0, -20.0, -26.0, -32.0, -38.0, -44.0, -50.0):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, ry, 0.02))
        bar = bpy.context.active_object
        bar.scale = (2.2, 0.14, 0.02)
        bar.data.materials.append(rail_cyan)

    # 4. Enclosed indoor hangar structural ribs (Y = +6, 0, -6, -11.5) — clean, NO mechanical arms
    for gy in (6.0, 0.0, -6.0, -11.5):
        # Left & right angled heavy wall columns
        for sx in (-7.2, 7.2):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, gy, 5.2))
            col = bpy.context.active_object
            col.scale = (1.1, 0.85, 10.6)
            col.data.materials.append(rib_mat)

            # Vertical recessed amber-cyan industrial accent strip on inner wall
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx * 0.91, gy, 3.6))
            accent = bpy.context.active_object
            accent.scale = (0.06, 0.18, 4.2)
            accent.data.materials.append(amber_warn)

        # Overhead ceiling girder beam
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, gy, 10.3))
        beam = bpy.context.active_object
        beam.scale = (15.5, 0.90, 0.95)
        beam.data.materials.append(rib_mat)

        # Linear white-blue hangar strip light mounted under girder (gives crisp specular bands!)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, gy, 9.75))
        strip = bpy.context.active_object
        strip.scale = (8.5, 0.24, 0.08)
        strip.data.materials.append(strip_mat)

    # 5. Three concentric glowing cyan energy rings along the extended outer runway
    for ry, rad in ((-20.0, 7.2), (-34.0, 8.2), (-48.0, 9.2)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=rad, minor_radius=0.14,
            major_segments=48, minor_segments=12,
            location=(0.0, ry, 5.2),
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
        torus = bpy.context.active_object
        torus.data.materials.append(ring_cyan)


def add_hangar_lights():
    """High-contrast metallic specular lighting rig:
    - Narrow overhead strip lights for sharp specular bands on metallic bevels
    - Warm golden-amber side key (sunlight from space / Golden Hub)
    - Cool cyan front-rim light from the launch mouth (-Y)
    - Subtle rear fill so backpack & nozzle details stay crisp."""
    lights = [
        # (name, type, loc, rot_deg, energy, color, size, size_y)
        ("OverheadStrip_1", "AREA", (0.0, 1.2, 8.2), (10, 0, 0), 2200, (0.92, 0.96, 1.0), 5.5, 0.45),
        ("OverheadStrip_2", "AREA", (0.0, -3.5, 8.2), (-25, 0, 0), 1800, (0.85, 0.93, 1.0), 5.5, 0.45),
        ("GoldenSideKey", "AREA", (6.5, 2.5, 5.4), (55, 0, 112), 2600, (1.0, 0.86, 0.68), 2.4, 1.6),
        ("CyanLaunchRim", "AREA", (-3.8, -6.5, 4.2), (-72, 0, -32), 2400, (0.28, 0.86, 1.0), 3.0, 2.2),
        ("RearSpecularFill", "AREA", (-4.8, 5.8, 3.8), (68, 0, -142), 950, (0.78, 0.88, 1.0), 2.2, 1.8),
        ("LowDeckBounce", "AREA", (0.0, 3.5, 0.6), (112, 0, 0), 320, (0.35, 0.78, 1.0), 3.2, 1.2),
    ]
    for name, ltype, loc, rot_deg, energy, color, sx, sy in lights:
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = color
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        lo = bpy.data.objects.new(name=name, object_data=ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.scene.collection.objects.link(lo)


def make_plasma_flame_mat(name, core_color, edge_color, strength=18.0, alpha_power=1.6):
    """Volumetric-looking additive plasma cone material using Layer Weight Fresnel falloff
    so flames look sharp, luminous, and softly feathered at the silhouette edges."""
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

    # Facing (1 at center, 0 at glancing edge)
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0

    pwr = nt.nodes.new("ShaderNodeMath")
    pwr.operation = "POWER"
    pwr.inputs[1].default_value = alpha_power

    # Taper along cone length (Generated Z: 0 at tip, 1 at nozzle base)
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


def attach_aligned_thruster_flame(
    name,
    origin_world,
    direction_world,
    radius=0.14,
    length=1.15,
    core_mat=None,
    outer_mat=None,
):
    """Spawn a sleek, symmetrical dual-layer thruster plasma plume precisely centered
    on `origin_world` and aligned along `direction_world` (pointing away from nozzle)."""
    d = direction_world.normalized()
    # Blender cone has base at Z = -depth/2, tip at Z = +depth/2.
    # We want base at origin_world (with slight inset) and tip extending along +d!
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d)

    for suffix, r_scale, l_scale, mat in (
        ("Outer", 1.0, 1.0, outer_mat),
        ("Core", 0.52, 0.68, core_mat),
    ):
        r = radius * r_scale
        l = length * l_scale
        bpy.ops.mesh.primitive_cone_add(
            vertices=28,
            radius1=r,
            radius2=r * 0.04,
            depth=l,
            end_fill_type="NOTHING",
            location=(0.0, 0.0, 0.0),
        )
        cone = bpy.context.active_object
        cone.name = f"{name}_{suffix}"
        # Place base right at origin_world, extending along d
        cone.location = origin_world + d * (l * 0.5 - 0.03)
        cone.rotation_mode = "QUATERNION"
        cone.rotation_quaternion = quat
        cone.data.materials.append(mat)

    # Subtle inner nozzle glow right inside the throat (not oversized)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=radius * 0.45, location=origin_world + d * 0.02)
    throat = bpy.context.active_object
    throat.name = f"{name}_Throat"
    throat.scale = (1.0, 1.0, 0.35)
    throat.rotation_mode = "QUATERNION"
    throat.rotation_quaternion = quat
    throat.data.materials.append(core_mat)

    # Small point light behind nozzle for authentic cyan/blue bounce on nearby armor
    ld = bpy.data.lights.new(name=f"{name}_Glow", type="POINT")
    ld.energy = 140.0 * (radius / 0.14)
    ld.color = (0.25, 0.85, 1.0)
    ld.shadow_soft_size = radius * 1.5
    lo = bpy.data.objects.new(name=f"{name}_Glow", object_data=ld)
    lo.location = origin_world + d * (length * 0.35)
    bpy.context.scene.collection.objects.link(lo)


def find_node(name):
    for obj in bpy.data.objects:
        if obj.name == name:
            return obj
    return None


def look_at(cam_obj, target_vec):
    direction = Vector(target_vec) - cam_obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()


def render_mech_showcase(glb_path, mech_name, shots, thruster_specs):
    clear_scene()
    scene = bpy.context.scene
    setup_cycles(scene, width=1120, height=700, samples=24)
    build_hangar_world(scene)
    build_launch_deck_env()
    add_hangar_lights()

    bpy.ops.import_scene.gltf(filepath=glb_path)
    bpy.context.view_layer.update()

    # Create plasma materials (sleek translucent ice-cyan/electric-blue plasma exhaust)
    core_mat = make_plasma_flame_mat(
        f"{mech_name}_FlameCore",
        core_color=(0.88, 0.98, 1.0),
        edge_color=(0.18, 0.82, 1.0),
        strength=18.0,
        alpha_power=1.3,
    )
    outer_mat = make_plasma_flame_mat(
        f"{mech_name}_FlameOuter",
        core_color=(0.18, 0.78, 1.0),
        edge_color=(0.04, 0.28, 0.92),
        strength=9.5,
        alpha_power=2.2,
    )

    # Attach perfectly symmetrical, neatly aligned thruster flames
    for node_name, direction, radius, length in thruster_specs:
        node = find_node(node_name)
        if node is None:
            print(f"[WARN] {mech_name}: node '{node_name}' not found!")
            continue
        pos = node.matrix_world.translation.copy()
        print(f"[{mech_name}] Attaching flame to {node_name} at {tuple(round(v, 3) for v in pos)}")
        attach_aligned_thruster_flame(
            name=f"{mech_name}_{node_name}_Flame",
            origin_world=pos,
            direction_world=Vector(direction),
            radius=radius,
            length=length,
            core_mat=core_mat,
            outer_mat=outer_mat,
        )

    # Create camera
    cam_data = bpy.data.cameras.new("ShowcaseCam")
    cam_obj = bpy.data.objects.new("ShowcaseCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    for shot_name, cam_loc, target, lens, out_path in shots:
        cam_obj.location = Vector(cam_loc)
        cam_data.lens = lens
        look_at(cam_obj, target)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        scene.render.filepath = out_path
        print(f"[{mech_name}] Rendering {shot_name} -> {out_path}")
        bpy.ops.render.render(write_still=True)


def main():
    # 1. Vanguard-01 (Pelvis ~2.84m, total height ~5.3m, facing -Y, back at +Y)
    # Thruster flames point cleanly backward (+Y) and slightly downward (-Z ~ 22 deg), perfectly parallel!
    v_dir = (0.0, 0.93, -0.37)
    render_mech_showcase(
        glb_path=os.path.join(REPO_ROOT, "assets/vanguard-01/vanguard-01.glb"),
        mech_name="Vanguard-01",
        thruster_specs=[
            ("Thruster_L", v_dir, 0.135, 1.35),
            ("Thruster_R", v_dir, 0.135, 1.35),
        ],
        shots=[
            (
                "rear_launch_detail",
                (-4.35, 8.20, 3.15),   # Full-body V1 launch-bay rear 3/4 view (mech + sled + extended runway + 3 rings)
                (0.45, -3.20, 2.70),
                30.0,
                os.path.join(REPO_ROOT, "assets/vanguard-01/renders/vanguard-01-pbr-launch-detail.png"),
            ),
        ],
    )

    # 2. Kestrel-02 (Pelvis ~3.38m, total height ~5.8m, facing -Y, back at +Y)
    # Main backpack thrusters + calf vernier jets all neatly aligned parallel backward-downward!
    k_main_dir = (0.0, 0.92, -0.39)
    k_calf_dir = (0.0, 0.84, -0.54)
    render_mech_showcase(
        glb_path=os.path.join(REPO_ROOT, "assets/kestrel-02/kestrel-02.glb"),
        mech_name="Kestrel-02",
        thruster_specs=[
            ("Thruster_L", k_main_dir, 0.130, 1.40),
            ("Thruster_R", k_main_dir, 0.130, 1.40),
            ("CalfJet_L", k_calf_dir, 0.080, 0.72),
            ("CalfJet_R", k_calf_dir, 0.080, 0.72),
        ],
        shots=[
            (
                "rear_launch_detail",
                (-4.75, 8.85, 3.45),   # Full-body V1 launch-bay rear 3/4 view
                (0.45, -3.20, 3.00),
                30.0,
                os.path.join(REPO_ROOT, "assets/kestrel-02/renders/kestrel-02-pbr-launch-detail.png"),
            ),
            (
                "front_pbr_detail",
                (3.85, -7.25, 3.55),   # Full-body front 3/4 view to verify deepened titanium-blue & metallic reflections
                (0.0, 0.0, 3.05),
                35.0,
                os.path.join(REPO_ROOT, "assets/kestrel-02/renders/kestrel-02-pbr-front-detail.png"),
            ),
        ],
    )
    print("[DONE] All launch-angle PBR renders completed!")


if __name__ == "__main__":
    main()
