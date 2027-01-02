"""
Build the Starbreak Stage-1 Launch Bay v3 using REAL SCULPTED CC0 SCI-FI KITBASH 3D MODELS
and REAL 2K POLY HAVEN SCANNED INDUSTRIAL METAL PBR TEXTURES!

Kitbash Assets (CC0, downloaded into assets/launch-bay/kitbash/):
  - sci-fi-corridor-section.glb  -> Monumental 30m-wide octagonal ribbed indoor hangar tunnel (3x arrayed)
  - sci-fi-portal-gate.glb       -> 4x monumental 31m circular electromagnetic accelerator gates (center hollowed!)
  - sci-fi-landing-pad.glb       -> Detailed mechanical LaunchSled catapult carriage (yellow-black hazard rim + legs)
  - sci-fi-teleporter-pad.glb    -> Glowing low-profile deck pad inlaid on LaunchSled
  - sci-fi-tech-pillar.glb       -> 8x beveled vented sci-fi structural columns lining hangar bays
  - sci-fi-power-generator.glb   -> 6x glowing amber reactor cores recessed along hangar walls (NO mechanical arms!)
  - sci-fi-cargo-crate.glb       -> Hangar deck industrial equipment props
  - sci-fi-antenna-dish.glb      -> Exterior station rooftop communications dish array

Poly Haven Scanned 2K PBR Textures (CC0, assets/launch-bay/textures/polyhaven/):
  - metal_plate_03 (Diffuse + nor_gl + arm) -> Real worn dark diamond-plate steel runway deck
  - blue_metal_plate (Diffuse + nor_gl + arm) -> Real scuffed industrial steel hull & curbs

Outputs:
  - assets/launch-bay/launch-bay.blend
  - assets/launch-bay/launch-bay.glb

Run:
    blender --background --python assets/launch-bay/build_launch_bay.py
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "launch-bay")
KIT_DIR = os.path.join(OUT_DIR, "kitbash")
PH_DIR = os.path.join(OUT_DIR, "textures", "polyhaven")
BLEND_PATH = os.path.join(OUT_DIR, "launch-bay.blend")
GLB_PATH = os.path.join(OUT_DIR, "launch-bay.glb")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# Poly Haven Real Scanned 2K PBR Materials + Emissive Accents
# ---------------------------------------------------------------------------
def make_polyhaven_pbr(name, prefix, tint=(1.0, 1.0, 1.0), metallic_boost=0.85, rough_scale=0.65, normal_strength=1.25):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Metallic"].default_value = metallic_boost

    img_diff = bpy.data.images.load(os.path.join(PH_DIR, f"{prefix}_Diffuse.jpg"), check_existing=True)
    img_arm = bpy.data.images.load(os.path.join(PH_DIR, f"{prefix}_arm.jpg"), check_existing=True)
    img_arm.colorspace_settings.name = "Non-Color"
    img_nor = bpy.data.images.load(os.path.join(PH_DIR, f"{prefix}_nor_gl.jpg"), check_existing=True)
    img_nor.colorspace_settings.name = "Non-Color"

    t_diff = nt.nodes.new("ShaderNodeTexImage")
    t_diff.image = img_diff
    t_diff.location = (-420, 260)

    # Darken/tint scanned metal to match gritty sci-fi hangar palette
    mix_tint = nt.nodes.new("ShaderNodeMix")
    mix_tint.data_type = "RGBA"
    mix_tint.blend_type = "MULTIPLY"
    mix_tint.inputs[0].default_value = 1.0
    mix_tint.inputs[7].default_value = (*tint, 1.0)
    mix_tint.location = (-80, 260)

    t_arm = nt.nodes.new("ShaderNodeTexImage")
    t_arm.image = img_arm
    t_arm.location = (-460, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-200, -20)
    r_mul = nt.nodes.new("ShaderNodeMath")
    r_mul.operation = "MULTIPLY"
    r_mul.inputs[1].default_value = rough_scale
    r_mul.use_clamp = True
    r_mul.location = (20, -20)

    t_nor = nt.nodes.new("ShaderNodeTexImage")
    t_nor.image = img_nor
    t_nor.location = (-460, -320)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nmap.location = (-120, -320)

    nt.links.new(t_diff.outputs["Color"], mix_tint.inputs[6])
    nt.links.new(mix_tint.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(t_arm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], r_mul.inputs[0])
    nt.links.new(r_mul.outputs["Value"], bsdf.inputs["Roughness"])
    nt.links.new(t_nor.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_emissive_mat(name, color, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.15
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def make_metal_mat(name, color, metallic=0.92, roughness=0.22):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


# ---------------------------------------------------------------------------
# Kitbash GLB Loader & PBR Enhancer (with Instancing for Tiny GLB Size!)
# ---------------------------------------------------------------------------
def import_kitbash_mesh(slug, darken=0.45, metallic_floor=0.72, roughness_scale=0.65, hollow_portal=False, trim_landing_pad=False):
    """Import a CC0 kitbash GLB, merge into a single clean Mesh datablock normalized at origin,
    enhance its PBR material into gritty metallic sci-fi tone, and optionally apply surgical bmesh edits."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(KIT_DIR, f"{slug}.glb"))
    bpy.context.view_layer.update()
    imported = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in imported if o.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"No mesh in {slug}.glb")

    # Bake world transforms into mesh data & join if multiple
    bm = bmesh.new()
    mat_ref = None
    for mobj in meshes:
        if mat_ref is None and mobj.data.materials:
            mat_ref = mobj.data.materials[0]
        tmp = bmesh.new()
        tmp.from_mesh(mobj.data)
        tmp.transform(mobj.matrix_world)
        # Copy into main bm
        tmp_mesh = bpy.data.meshes.new("_tmp_join")
        tmp.to_mesh(tmp_mesh)
        tmp.free()
        bm.from_mesh(tmp_mesh)
        bpy.data.meshes.remove(tmp_mesh)

    # Remove temporary imported objects
    for o in imported:
        bpy.data.objects.remove(o, do_unlink=True)

    # Surgical edit 1: Punch a 100% OPEN through-hole through both front vortex AND solid back plate of sci-fi-portal-gate!
    if hollow_portal:
        del_faces = []
        for f in bm.faces:
            c = f.calc_center_median()
            # Cut all faces inside the circular portal opening (center at X=0, Z=+0.15, radius=0.63) across ALL Y!
            r = math.hypot(c.x, c.z - 0.15)
            if r < 0.63:
                del_faces.append(f)
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
            print(f"[Kitbash] Punched full open through-hole ({len(del_faces)} faces) in {slug}")

    # Surgical edit 2: Trim the tall tripod legs of sci-fi-landing-pad below Z = -0.18 so it rides low on catapult rails!
    if trim_landing_pad:
        del_verts = [v for v in bm.verts if v.co.z < -0.18]
        if del_verts:
            bmesh.ops.delete(bm, geom=del_verts, context="VERTS")
            print(f"[Kitbash] Trimmed {len(del_verts)} lower tripod verts from {slug} for low-profile LaunchSled")

    # Re-center XY and align bottom Z = 0.0 (or top Z = 0.0 for sled)
    if len(bm.verts) > 0:
        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        z_ref = max(zs) if trim_landing_pad else min(zs)
        for v in bm.verts:
            v.co.x -= cx
            v.co.y -= cy
            v.co.z -= z_ref

    mesh_data = bpy.data.meshes.new(f"Kit_{slug}")
    bm.normal_update()
    bm.to_mesh(mesh_data)
    bm.free()

    # Enhance the imported material into crisp gritty metallic sci-fi PBR
    if mat_ref is not None:
        mat_ref.name = f"Mat_{slug}"
        if mat_ref.use_nodes:
            nt = mat_ref.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is not None:
                # Darken bright white/grey kitbash albedo via Multiply node if needed
                if darken < 0.99 and bsdf.inputs["Base Color"].is_linked:
                    src_sock = bsdf.inputs["Base Color"].links[0].from_socket
                    nt.links.remove(bsdf.inputs["Base Color"].links[0])
                    mul = nt.nodes.new("ShaderNodeMix")
                    mul.data_type = "RGBA"
                    mul.blend_type = "MULTIPLY"
                    mul.inputs[0].default_value = 1.0
                    mul.inputs[7].default_value = (darken, darken * 1.04, darken * 1.12, 1.0)
                    nt.links.new(src_sock, mul.inputs[6])
                    nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
                # Boost metallic sheen & tighten roughness
                if not bsdf.inputs["Metallic"].is_linked:
                    bsdf.inputs["Metallic"].default_value = max(bsdf.inputs["Metallic"].default_value, metallic_floor)
                if not bsdf.inputs["Roughness"].is_linked:
                    bsdf.inputs["Roughness"].default_value = max(0.18, bsdf.inputs["Roughness"].default_value * roughness_scale)
        mesh_data.materials.append(mat_ref)

    return mesh_data


def spawn_instance(name, mesh_data, loc, scale=(1, 1, 1), rot_deg=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, mesh_data)
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# Fast Structural Helper for 146m Runway Deck & Under-Trusses (Poly Haven 2K PBR)
# ---------------------------------------------------------------------------
class RunwayBuilder:
    def __init__(self, name, mats_dict):
        self.name = name
        self.mats_dict = mats_dict
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
        self.mat_keys = []
        self.mat_index = {}

    def _midx(self, key):
        if key not in self.mat_index:
            self.mat_index[key] = len(self.mat_keys)
            self.mat_keys.append(key)
        return self.mat_index[key]

    def _uv(self, faces, scale=6.0):
        for f in faces:
            if not f.is_valid:
                continue
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    loop[self.uv_layer].uv = (co.x / scale, co.y / scale)
                elif ax >= ay and ax >= az:
                    loop[self.uv_layer].uv = (co.y / scale, co.z / scale)
                else:
                    loop[self.uv_layer].uv = (co.x / scale, co.z / scale)

    def add_box(self, center, size, mat_key, rot_euler=(0, 0, 0), bevel=0.0, uv_scale=6.0):
        idx = self._midx(mat_key)
        xform = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=xform)
        verts = ret["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        if bevel > 0.0:
            edges = list({e for v in verts for e in v.link_edges})
            bev = bmesh.ops.bevel(self.bm, geom=edges, offset=bevel, offset_type="OFFSET", segments=1, affect="EDGES", clamp_overlap=True)
            faces = list({f for f in faces if f.is_valid} | set(bev.get("faces", [])))
        for f in faces:
            if f.is_valid:
                f.material_index = idx
        self.bm.normal_update()
        self._uv(faces, uv_scale)

    def add_strut(self, p0, p1, radius, mat_key, segs=6):
        v0, v1 = Vector(p0), Vector(p1)
        diff = v1 - v0
        if diff.length < 1e-4:
            return
        quat = Vector((0, 0, 1)).rotation_difference(diff.normalized())
        xform = Matrix.Translation((v0 + v1) * 0.5) @ quat.to_matrix().to_4x4()
        idx = self._midx(mat_key)
        ret = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=diff.length, matrix=xform)
        faces = list({f for v in ret["verts"] for f in v.link_faces})
        for f in faces:
            if f.is_valid:
                f.material_index = idx
                f.smooth = (segs >= 10)
        self._uv(faces, 6.0)

    def finalize(self, parent=None):
        mesh = bpy.data.meshes.new(self.name)
        self.bm.normal_update()
        self.bm.to_mesh(mesh)
        self.bm.free()
        for k in self.mat_keys:
            mesh.materials.append(self.mats_dict[k])
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        if parent is not None:
            obj.parent = parent
        return obj


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    clear_scene()

    # 1. Load Poly Haven 2K Scanned Industrial Metal PBR Materials
    mats = {
        "ph_deck": make_polyhaven_pbr("PH_DiamondPlate_Deck", "metal_plate_03", tint=(0.68, 0.74, 0.84), metallic_boost=0.88, rough_scale=0.58, normal_strength=1.45),
        "ph_hull": make_polyhaven_pbr("PH_Armor_Hull", "blue_metal_plate", tint=(0.35, 0.42, 0.54), metallic_boost=0.85, rough_scale=0.62, normal_strength=1.35),
        "rail_chrome": make_metal_mat("Bay_Rail_Chrome", (0.20, 0.24, 0.30), metallic=0.95, roughness=0.16),
        "truss_dark": make_metal_mat("Bay_Truss_Iron", (0.04, 0.046, 0.058), metallic=0.88, roughness=0.34),
        "pipe_copper": make_metal_mat("Bay_Pipe_Copper", (0.58, 0.32, 0.14), metallic=0.92, roughness=0.22),
        "emissive_cyan": make_emissive_mat("Bay_Emissive_Cyan", (0.12, 0.88, 1.0), 14.0),
        "emissive_ring": make_emissive_mat("Bay_Emissive_Ring", (0.16, 0.88, 1.0), 22.0),
        "emissive_amber": make_emissive_mat("Bay_Emissive_Amber", (1.0, 0.50, 0.10), 9.0),
        "emissive_red": make_emissive_mat("Bay_Beacon_Red", (1.0, 0.14, 0.08), 14.0),
    }

    # 2. Import REAL Sculpted CC0 Sci-Fi Kitbash Modules (shared Mesh datablocks = ultra-light GLB!)
    m_corridor = import_kitbash_mesh("sci-fi-corridor-section", darken=0.14, metallic_floor=0.88, roughness_scale=0.50)
    m_portal = import_kitbash_mesh("sci-fi-portal-gate", darken=0.68, metallic_floor=0.85, roughness_scale=0.52, hollow_portal=True)
    m_sled = import_kitbash_mesh("sci-fi-landing-pad", darken=0.82, metallic_floor=0.85, roughness_scale=0.55, trim_landing_pad=True)
    m_telepad = import_kitbash_mesh("sci-fi-teleporter-pad", darken=0.85, metallic_floor=0.80, roughness_scale=0.50)
    m_pillar = import_kitbash_mesh("sci-fi-tech-pillar", darken=0.72, metallic_floor=0.86, roughness_scale=0.52)
    m_gen = import_kitbash_mesh("sci-fi-power-generator", darken=0.82, metallic_floor=0.82, roughness_scale=0.55)
    m_crate = import_kitbash_mesh("sci-fi-cargo-crate", darken=0.82, metallic_floor=0.80, roughness_scale=0.58)
    m_dish = import_kitbash_mesh("sci-fi-antenna-dish", darken=0.55, metallic_floor=0.85, roughness_scale=0.55)

    # Root hierarchy
    root = bpy.data.objects.new("LaunchBay_Root", None)
    bpy.context.scene.collection.objects.link(root)

    # --- A. MOVABLE SCULPTED LAUNCH SLED (`LaunchSled` + `MechAnchor`) ---
    # Real sculpted octagonal sci-fi landing pad (top flush at Z=0.0, ~6.8m wide!) + glowing deck inlay
    sled_root = bpy.data.objects.new("LaunchSled", None)
    sled_root.parent = root
    bpy.context.scene.collection.objects.link(sled_root)

    anchor = bpy.data.objects.new("MechAnchor", None)
    anchor.parent = sled_root
    bpy.context.scene.collection.objects.link(anchor)

    spawn_instance("LaunchSled_Pad", m_sled, (0.0, 0.0, 0.02), scale=(3.7, 3.9, 1.5), rot_deg=(0, 0, 0), parent=sled_root)
    spawn_instance("LaunchSled_CorePad", m_telepad, (0.0, 0.0, -0.06), scale=(2.3, 2.3, 0.45), rot_deg=(0, 0, 0), parent=sled_root)

    # --- B. MONUMENTAL INDOOR HANGAR (Real Sculpted Octagonal Corridor + Tech Pillars + Reactors, NO ARMS!) ---
    hangar_root = bpy.data.objects.new("Hangar_Structure", None)
    hangar_root.parent = root
    bpy.context.scene.collection.objects.link(hangar_root)

    # 3x Arrayed Sculpted Octagonal Sci-Fi Corridor Sections (rotated 90° Z so tunnel runs along -Y!)
    # Each scaled to ~32m wide x ~24m tall x ~15m deep -> 45m total indoor hangar bay!
    for i, cy in enumerate((11.0, -3.6, -18.2), start=1):
        spawn_instance(
            f"Hangar_Corridor_{i}", m_corridor,
            loc=(0.0, cy, -1.6),
            scale=(7.7, 17.2, 14.5),
            rot_deg=(0, 0, 90),
            parent=hangar_root,
        )

    # 8x Real Sculpted Sci-Fi Tech Pillars (vented dark gunmetal columns with glowing cyan vertical strips!)
    for idx, py in enumerate((12.0, 2.5, -7.0, -16.5)):
        for side, sx in (("L", -12.2), ("R", 12.2)):
            spawn_instance(
                f"Hangar_Pillar_{side}_{idx+1}", m_pillar,
                loc=(sx, py, 2.2),
                scale=(2.3, 2.3, 7.0),
                rot_deg=(0, 0, 90 if sx > 0 else -90),
                parent=hangar_root,
            )

    # 6x Real Sculpted Sci-Fi Power Generators (glowing amber reactor cores lining the walls — NO mechanical arms!)
    for idx, py in enumerate((7.2, -2.2, -11.8)):
        for side, sx in (("L", -10.8), ("R", 10.8)):
            spawn_instance(
                f"Hangar_Generator_{side}_{idx+1}", m_gen,
                loc=(sx, py, 1.8),
                scale=(2.1, 2.1, 3.6),
                rot_deg=(0, 0, -90 if sx > 0 else 90),
                parent=hangar_root,
            )

    # 4x Real Sculpted Industrial Cargo Crates tucked neatly along outer floor margins for scale
    for idx, (cx, cy, rotz) in enumerate(((-10.2, 6.0, 12), (-10.4, -10.0, -8), (10.2, 4.5, -14), (10.5, -12.5, 6))):
        spawn_instance(f"Hangar_Crate_{idx+1}", m_crate, loc=(cx, cy, -0.55), scale=(1.4, 1.4, 1.4), rot_deg=(0, 0, rotz), parent=hangar_root)

    # Exterior Rooftop Communications Dishes mounted on top of the hangar shell
    for idx, (dx, dy) in enumerate(((-8.0, -16.0), (8.0, -16.0), (0.0, 4.0))):
        spawn_instance(f"Station_Dish_{idx+1}", m_dish, loc=(dx, dy, 22.8), scale=(3.4, 3.4, 3.4), rot_deg=(0, 0, -15 + idx * 15), parent=hangar_root)

    # --- C. 184m / 146m OUTDOOR CANTILEVERED RUNWAY (Real Poly Haven 2K Scanned Metal PBR!) ---
    rb = RunwayBuilder("Runway_Deck", mats)
    # Full indoor floor + 146m cantilevered outdoor runway (Y = +18 to -168, length = 186m!)
    rb.add_box((0.0, -2.0, -1.15), (30.0, 42.0, 1.20), "ph_deck", uv_scale=5.0)
    track_len, track_cy = 186.0, -75.0
    rb.add_box((0.0, track_cy, -0.82), (14.8, track_len, 0.72), "ph_deck", bevel=0.06, uv_scale=5.5)

    # Outdoor raised armored curbs & twin side power pipelines (Y = -25 to -168, length = 143m)
    out_len, out_cy = 143.0, -96.5
    for sx in (-1.0, 1.0):
        rb.add_box((sx * 8.1, out_cy, -0.35), (1.7, out_len, 1.45), "ph_hull", bevel=0.10, uv_scale=6.0)
        rb.add_strut((sx * 9.0, -25.0, 0.20), (sx * 9.0, -167.0, 0.20), 0.26, "rail_chrome", segs=10)
        rb.add_strut((sx * 9.1, -25.0, -0.40), (sx * 9.1, -167.0, -0.40), 0.18, "pipe_copper", segs=8)

    # Triangulated open steel space-frame trusses beneath the 143m outdoor cantilever runway
    for sx in (-6.2, 0.0, 6.2):
        rb.add_box((sx, out_cy, -4.4), (0.95, out_len - 4.0, 0.95), "truss_dark", bevel=0.04)
    for gy in range(-28, -164, -12):
        y0, y1 = float(gy), float(gy - 12)
        rb.add_box((0.0, y0, -1.65), (16.6, 0.95, 1.15), "ph_hull", bevel=0.05)
        rb.add_box((0.0, y0, -4.40), (13.4, 0.75, 0.75), "truss_dark")
        for sx in (-6.2, 6.2):
            rb.add_strut((sx, y0, -1.2), (sx, y0, -4.4), 0.22, "truss_dark", segs=6)
            rb.add_strut((sx, y0, -1.2), (sx, y1, -4.4), 0.18, "truss_dark", segs=6)
        for sx in (-1.0, 1.0):
            rb.add_box((sx * 7.6, y0, 0.65), (0.34, 0.55, 0.60), "truss_dark", bevel=0.04)
            rb.add_box((sx * 7.4, y0, 0.80), (0.14, 0.42, 0.22), "emissive_amber")

    # Twin chrome magnetic catapult rails + glowing cyan induction strips (full 186m!)
    for sx in (-1.0, 1.0):
        rb.add_box((sx * 2.85, track_cy, -0.40), (0.58, track_len - 2.0, 0.24), "rail_chrome", bevel=0.03)
        rb.add_box((sx * 2.42, track_cy, -0.27), (0.14, track_len - 2.0, 0.06), "emissive_cyan")
        rb.add_box((sx * 5.85, track_cy, -0.43), (0.15, track_len - 4.0, 0.05), "emissive_cyan")

    # Transverse electromagnetic accelerator bars down the track
    for ry in range(-8, -166, -7):
        rb.add_box((0.0, float(ry), -0.41), (4.2, 0.22, 0.04), "emissive_cyan")

    # Beveled launch tip prow
    rb.add_box((0.0, -169.5, -0.72), (16.4, 3.4, 1.05), "ph_hull", rot_euler=(math.radians(8), 0, 0), bevel=0.12)
    rb.add_box((0.0, -171.1, -0.44), (14.6, 0.26, 0.26), "emissive_cyan")
    rb.finalize(parent=root)

    # --- D. 4x WIDELY SPACED REAL SCULPTED ACCELERATOR GATES (`GateRing_1..4`, 38m spacing!) ---
    for i, ry in enumerate((-42.0, -80.0, -118.0, -156.0), start=1):
        # Real sculpted circular sci-fi portal gate (hollowed center!) scaled to ~31m monumental diameter
        gate = spawn_instance(
            f"GateRing_{i}", m_portal,
            loc=(0.0, ry, -4.2),
            scale=(16.5, 5.2, 16.5),
            rot_deg=(0, 0, 0),
            parent=root,
        )
        # Smooth dark-metallic inner collar bezel cleanly framing the hollowed portal opening (zero jagged seam!)
        bpy.ops.mesh.primitive_torus_add(
            major_radius=11.05, minor_radius=0.58,
            major_segments=56, minor_segments=12,
            location=(0.0, ry, 12.6),
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
        collar = bpy.context.active_object
        collar.name = f"GateRing_{i}_Bezel"
        collar.scale = (1.0, 1.0, 1.35)
        collar.data.materials.append(mats["truss_dark"])
        collar.parent = root

        # Crisp glowing cyan plasma inner accelerator ring lining the inside of the bezel!
        bpy.ops.mesh.primitive_torus_add(
            major_radius=10.38, minor_radius=0.38,
            major_segments=56, minor_segments=12,
            location=(0.0, ry, 12.6),
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
        ring_glow = bpy.context.active_object
        ring_glow.name = f"GateRing_{i}_Glow"
        ring_glow.data.materials.append(mats["emissive_ring"])
        ring_glow.parent = root

    # Stats
    unique_meshes = {o.data for o in bpy.data.objects if o.type == "MESH"}
    unique_tris = sum(sum(len(p.vertices) - 2 for p in m.polygons) for m in unique_meshes)
    inst_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[LaunchBay v3 KITBASH] objects={len(bpy.data.objects)}, unique_tris={unique_tris}, instanced_tris={inst_tris}")

    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[LaunchBay v3] Saved {BLEND_PATH}")

    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=False,  # Preserve mesh instancing in glTF so file size stays super lean!
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=85,
    )
    print(f"[LaunchBay v3] Exported {GLB_PATH} ({os.path.getsize(GLB_PATH) / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
