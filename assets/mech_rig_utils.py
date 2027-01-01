"""
mech_rig_utils.py — Shared Blender 4.0+ Utilities for Hunyuan3D FBX Rig Splitting,
Clean Bisecting/Capping, Joint Hierarchy Assembly, GLB Export & Verification Renders.
"""

import math
import os
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


# ---------------------------------------------------------------------------
# FBX Import & Geometry Cleanup
# ---------------------------------------------------------------------------
def import_fbx_clean(fbx_path, pitch_level_deg=0.0, center_x_mode="bbox"):
    """
    Reset scene, import FBX, drop cameras/lights, bake world transform into mesh verts,
    triangulate ONLY n-gons (preserving quads & UVs), optionally level X-pitch,
    center X around 0.0, and ground min Z at 0.000.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    bpy.ops.import_scene.fbx(filepath=fbx_path)

    for obj in list(bpy.data.objects):
        if obj.type != 'MESH':
            bpy.data.objects.remove(obj, do_unlink=True)

    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    assert meshes, f"No mesh found in {fbx_path}"

    if len(meshes) > 1:
        bpy.ops.object.select_all(action='DESELECT')
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
    obj = meshes[0]
    bpy.context.view_layer.update()

    # Bake world transform directly into mesh vertices
    mw = obj.matrix_world.copy()
    obj.data.transform(mw)
    obj.matrix_world = Matrix.Identity(4)

    # Optional tiny pitch correction around world X to level tilted feet
    if abs(pitch_level_deg) > 1e-4:
        rot_x = Matrix.Rotation(math.radians(pitch_level_deg), 4, 'X')
        obj.data.transform(rot_x)

    # Triangulate ONLY n-gons (> 4 sides); preserve all quads & UVs
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    if mw.determinant() < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)

    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    if center_x_mode == "bbox":
        cx = 0.5 * (min(xs) + max(xs))
    else:
        cx = sum(xs) / len(xs)
    min_z = min(zs)

    shift = Vector((-cx, 0.0, -min_z))
    for v in bm.verts:
        v.co += shift

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    print(f"[mech_rig_utils] Imported {os.path.basename(fbx_path)}: "
          f"verts={len(obj.data.vertices)}, polys={len(obj.data.polygons)}, "
          f"triangulated_ngons={len(ngons)}, shift=({shift.x:+.4f},{shift.y:+.4f},{shift.z:+.4f})")
    return obj


# ---------------------------------------------------------------------------
# Connected Component Extraction (UV-Preserving)
# ---------------------------------------------------------------------------
def _copy_subset_bmesh(src_bm, vert_set, uv_names):
    dst = bmesh.new()
    dst_uvs = [dst.loops.layers.uv.new(un) for un in uv_names]
    src_uvs = [src_bm.loops.layers.uv.get(un) for un in uv_names]

    vmap = {}
    for sv in vert_set:
        vmap[sv] = dst.verts.new(sv.co)
    dst.verts.ensure_lookup_table()

    for f in src_bm.faces:
        if all(v in vmap for v in f.verts):
            try:
                nf = dst.faces.new([vmap[v] for v in f.verts])
                nf.material_index = f.material_index
                nf.smooth = f.smooth
                for si, su in enumerate(src_uvs):
                    if su is None:
                        continue
                    du = dst_uvs[si]
                    for sl, dl in zip(f.loops, nf.loops):
                        dl[du].uv = sl[su].uv.copy()
            except ValueError:
                pass
    return dst


def bmesh_stats(bm):
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    bmin = Vector((min(xs), min(ys), min(zs)))
    bmax = Vector((max(xs), max(ys), max(zs)))
    cent = Vector((sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs)))
    return {
        "verts": len(bm.verts),
        "faces": len(bm.faces),
        "min": bmin,
        "max": bmax,
        "center": cent,
    }


def extract_loose_parts(mesh_obj):
    """Return list of dicts {'bm', 'verts', 'faces', 'min', 'max', 'center'} sorted top-to-bottom."""
    src_bm = bmesh.new()
    src_bm.from_mesh(mesh_obj.data)
    uv_names = [l.name for l in src_bm.loops.layers.uv] or ["UVMap"]

    visited = set()
    parts = []
    for v in src_bm.verts:
        if v in visited:
            continue
        stack = [v]
        comp_verts = []
        visited.add(v)
        while stack:
            cur = stack.pop()
            comp_verts.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov not in visited:
                    visited.add(ov)
                    stack.append(ov)
        if len(comp_verts) < 3:
            continue
        sub_bm = _copy_subset_bmesh(src_bm, comp_verts, uv_names)
        if len(sub_bm.faces) == 0:
            sub_bm.free()
            continue
        info = bmesh_stats(sub_bm)
        info["bm"] = sub_bm
        parts.append(info)

    src_bm.free()
    parts.sort(key=lambda d: (-d["center"].z, d["center"].x))
    return parts


def clone_bmesh(bm):
    uv_names = [l.name for l in bm.loops.layers.uv] or ["UVMap"]
    return _copy_subset_bmesh(bm, list(bm.verts), uv_names)


def join_bmeshes(bm_list):
    """Merge multiple bmeshes into a single bmesh while preserving UVMap coordinates."""
    out = bmesh.new()
    uv_names = []
    for bm in bm_list:
        for l in bm.loops.layers.uv:
            if l.name not in uv_names:
                uv_names.append(l.name)
    if not uv_names:
        uv_names = ["UVMap"]
    out_uvs = [out.loops.layers.uv.new(un) for un in uv_names]

    for bm in bm_list:
        if len(bm.verts) == 0 or len(bm.faces) == 0:
            continue
        src_uvs = [bm.loops.layers.uv.get(un) for un in uv_names]
        vmap = {}
        for v in bm.verts:
            vmap[v] = out.verts.new(v.co)
        for f in bm.faces:
            try:
                nf = out.faces.new([vmap[v] for v in f.verts])
                nf.material_index = f.material_index
                nf.smooth = f.smooth
                for si, su in enumerate(src_uvs):
                    du = out_uvs[si]
                    if su is not None:
                        for sl, dl in zip(f.loops, nf.loops):
                            dl[du].uv = sl[su].uv.copy()
                    else:
                        for dl in nf.loops:
                            dl[du].uv = (0.02, 0.02)
            except ValueError:
                pass
    return out


# ---------------------------------------------------------------------------
# Clean Plane Bisect & Solid Interior Capping
# ---------------------------------------------------------------------------
def _cap_cut_boundaries(bm, plane_co, plane_no, cap_normal_dir, cap_uv=(0.02, 0.02), tol=6e-3):
    """Fill open boundary loops lying on the bisect plane and assign neutral dark UV."""
    pco = Vector(plane_co)
    pno = Vector(plane_no).normalized()
    uv_layers = list(bm.loops.layers.uv)
    existing_faces = set(bm.faces)

    b_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 1
        and abs((e.verts[0].co - pco).dot(pno)) < tol
        and abs((e.verts[1].co - pco).dot(pno)) < tol
    ]
    if not b_edges:
        return 0

    try:
        bmesh.ops.holes_fill(bm, edges=b_edges, sides=0)
    except Exception:
        pass

    # Fallback: group any remaining boundary edges into loops and edgeloop_fill
    rem_edges = [e for e in b_edges if e.is_valid and len(e.link_faces) == 1]
    visited_e = set()
    for e0 in rem_edges:
        if e0 in visited_e:
            continue
        loop_edges = []
        stack = [e0]
        visited_e.add(e0)
        while stack:
            ce = stack.pop()
            loop_edges.append(ce)
            for v in ce.verts:
                for ne in v.link_edges:
                    if ne in rem_edges and ne not in visited_e:
                        visited_e.add(ne)
                        stack.append(ne)
        if len(loop_edges) >= 3:
            try:
                bmesh.ops.contextual_create(bm, geom=loop_edges)
            except Exception:
                pass

    new_faces = [f for f in bm.faces if f not in existing_faces and f.is_valid]
    cdir = Vector(cap_normal_dir).normalized()
    for f in new_faces:
        f.normal_update()
        if f.normal.dot(cdir) < 0:
            f.normal_flip()
        f.smooth = False
        for ul in uv_layers:
            for loop in f.loops:
                loop[ul].uv = cap_uv

    # Triangulate large n-gon caps cleanly so glTF shading never glitches
    cap_ngons = [f for f in new_faces if f.is_valid and len(f.verts) > 4]
    if cap_ngons:
        bmesh.ops.triangulate(bm, faces=cap_ngons)
    return len(new_faces)


def bisect_bmesh_clean(bm, plane_co, plane_no, cap_uv=(0.02, 0.02)):
    """
    Split `bm` cleanly into (bm_pos, bm_neg) along plane (plane_co, plane_no).
    Preserves UVs across interpolated cut edges and caps open cut loops solidly.
    """
    pco = Vector(plane_co)
    pno = Vector(plane_no).normalized()

    bm_pos = clone_bmesh(bm)
    bm_neg = clone_bmesh(bm)

    g_pos = list(bm_pos.verts) + list(bm_pos.edges) + list(bm_pos.faces)
    bmesh.ops.bisect_plane(
        bm_pos, geom=g_pos, dist=1e-5,
        plane_co=pco, plane_no=pno,
        use_snap_center=False, clear_inner=True, clear_outer=False,
    )
    _cap_cut_boundaries(bm_pos, pco, pno, cap_normal_dir=-pno, cap_uv=cap_uv)

    g_neg = list(bm_neg.verts) + list(bm_neg.edges) + list(bm_neg.faces)
    bmesh.ops.bisect_plane(
        bm_neg, geom=g_neg, dist=1e-5,
        plane_co=pco, plane_no=pno,
        use_snap_center=False, clear_inner=False, clear_outer=True,
    )
    _cap_cut_boundaries(bm_neg, pco, pno, cap_normal_dir=pno, cap_uv=cap_uv)

    return bm_pos, bm_neg


def basis_from_z_axis(z_dir, hint_x=(1.0, 0.0, 0.0)):
    """Build a right-handed 3x3 rotation matrix whose local +Z aligns along `z_dir`."""
    z = Vector(z_dir).normalized()
    hx = Vector(hint_x)
    if abs(z.dot(hx.normalized())) > 0.92:
        hx = Vector((0.0, 1.0, 0.0))
    y = z.cross(hx).normalized()
    x = y.cross(z).normalized()
    return Matrix((
        (x.x, y.x, z.x),
        (x.y, y.y, z.y),
        (x.z, y.z, z.z),
    ))


# ---------------------------------------------------------------------------
# Rig Hierarchy Assembly & Uniform Baking
# ---------------------------------------------------------------------------
class RigBuilder:
    def __init__(self, col_name):
        self.col = bpy.data.collections.new(col_name)
        bpy.context.scene.collection.children.link(self.col)
        self.world_mats = {}
        self.nodes = {}
        self.joint_meshes = {}

    def add_node(self, name, pivot_world, parent=None, bmeshes=None, mat=None,
                 rot_mat3=None, auto_smooth_deg=42.0, local_transform=None):
        """
        Create an Empty joint node at `pivot_world` (world space) with optional rotation `rot_mat3`.
        If `bmeshes` is given, merges them into `<name>_Mesh` transformed cleanly into node-local space.
        If `local_transform` (4x4 Matrix) is given, applies it to the merged mesh in node-local space.
        """
        pw = Vector(pivot_world)
        wm = Matrix.Translation(pw)
        if rot_mat3 is not None:
            wm = wm @ rot_mat3.to_4x4()

        emp = bpy.data.objects.new(name, None)
        emp.empty_display_type = 'PLAIN_AXES'
        emp.empty_display_size = 0.06
        self.col.objects.link(emp)

        if parent is not None:
            emp.parent = parent
            p_wm = self.world_mats[parent.name]
            local_m = p_wm.inverted() @ wm
        else:
            local_m = wm

        loc, rot_q, scl = local_m.decompose()
        emp.location = loc
        emp.rotation_mode = 'XYZ'
        emp.rotation_euler = rot_q.to_euler('XYZ')
        emp.scale = scl

        self.world_mats[name] = wm
        self.nodes[name] = emp

        if bmeshes:
            merged = join_bmeshes(bmeshes)
            if len(merged.faces) > 0:
                inv_wm = wm.inverted()
                for v in merged.verts:
                    co = inv_wm @ v.co
                    if local_transform is not None:
                        co = local_transform @ co
                    v.co = co
                mesh = bpy.data.meshes.new(name + "_Mesh")
                merged.to_mesh(mesh)
                mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
                if hasattr(mesh, "use_auto_smooth"):
                    mesh.use_auto_smooth = True
                    mesh.auto_smooth_angle = math.radians(auto_smooth_deg)
                if mat is not None:
                    mesh.materials.append(mat)
                mobj = bpy.data.objects.new(name + "_Mesh", mesh)
                self.col.objects.link(mobj)
                mobj.parent = emp
                self.joint_meshes[name] = mobj
            merged.free()

        return emp

    def apply_uniform_scale(self, scale_factor):
        """Bake uniform scale directly into every Empty translation & Mesh vertex (scale remains 1,1,1)."""
        for obj in self.col.objects:
            obj.location = obj.location * scale_factor
            if obj.type == 'MESH':
                for v in obj.data.vertices:
                    v.co = v.co * scale_factor
                obj.data.update()
        bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# Verification Render Suite (No OIDN!)
# ---------------------------------------------------------------------------
def _make_flat_color_mat(name, rgba):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = 0.55
        bsdf.inputs["Metallic"].default_value = 0.08
    return mat


def _stitch_horizontal(paths, out_path):
    imgs = [bpy.data.images.load(p) for p in paths]
    w, h = imgs[0].size[0], imgs[0].size[1]
    arrs = []
    for im in imgs:
        buf = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        arrs.append(buf.reshape((h, w, 4)))
    out = bpy.data.images.new(os.path.basename(out_path), width=w * len(imgs), height=h, alpha=True)
    out.pixels.foreach_set(np.concatenate(arrs, axis=1).ravel())
    out.filepath_raw = out_path
    out.file_format = 'PNG'
    out.save()


def render_verification_suite(col_mech, rig_nodes, out_dir, prefix, pose_fn,
                              joint_colors, ref_image_path=None):
    """
    Render orthographic turnaround, 3/4 front hero, 3/4 rear launch, and side-by-side
    color-coded joint map + posed action test (`<prefix>-rig-exploded.png`).
    """
    os.makedirs(out_dir, exist_ok=True)
    bpy.context.view_layer.update()

    # Compute world bounding box
    min_c = Vector((1e9, 1e9, 1e9))
    max_c = Vector((-1e9, -1e9, -1e9))
    for o in col_mech.all_objects:
        if o.type != 'MESH':
            continue
        for c in o.bound_box:
            wc = o.matrix_world @ Vector(c)
            min_c.x = min(min_c.x, wc.x); min_c.y = min(min_c.y, wc.y); min_c.z = min(min_c.z, wc.z)
            max_c.x = max(max_c.x, wc.x); max_c.y = max(max_c.y, wc.y); max_c.z = max(max_c.z, wc.z)
    center = 0.5 * (min_c + max_c)
    dims = max_c - min_c
    max_h = max(dims.z, dims.x * 1.15)
    dist = max_h * 2.4

    col_studio = bpy.data.collections.new("Studio")
    bpy.context.scene.collection.children.link(col_studio)

    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = False  # apt Blender 4.0.2 has no OIDN!
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = False

    vt_items = [i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items]
    scene.view_settings.view_transform = 'AgX' if 'AgX' in vt_items else 'Filmic'
    look_items = [i.identifier for i in scene.view_settings.bl_rna.properties['look'].enum_items]
    scene.view_settings.look = 'AgX - Medium High Contrast' if 'AgX - Medium High Contrast' in look_items else 'None'
    scene.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.48, 0.44, 0.42, 1.0)
        bg.inputs["Strength"].default_value = 0.96

    # Shadow-catcher floor scaled to mech height
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=max_h * 5.0)
    fmesh = bpy.data.meshes.new("Studio_Floor_Mesh")
    bm.to_mesh(fmesh)
    bm.free()
    floor = bpy.data.objects.new("Studio_Floor", fmesh)
    floor.location = (0, 0, -0.002 * max_h)
    floor.is_shadow_catcher = True
    col_studio.objects.link(floor)

    def add_area(name, loc, tgt, energy, size, color=(1.0, 0.98, 0.95)):
        ld = bpy.data.lights.new(name, type='AREA')
        ld.energy = energy * (max_h / 2.0) ** 2
        ld.size = size * (max_h / 2.0)
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        col_studio.objects.link(lo)
        return lo

    s = max_h / 2.0
    add_area("Key_FL", (3.2 * s, -3.8 * s, 3.3 * s), (0, 0, center.z), 320, 2.6, (1.0, 0.97, 0.93))
    add_area("Fill_FR", (-3.5 * s, -2.9 * s, 2.1 * s), (0, 0, center.z), 175, 3.2, (0.90, 0.95, 1.0))
    add_area("Key_Back", (-2.6 * s, 3.9 * s, 3.2 * s), (0, 0, center.z), 300, 2.8, (1.0, 0.98, 0.95))
    add_area("Rim_BR", (3.0 * s, 3.4 * s, 2.3 * s), (0, 0, center.z), 175, 2.6, (0.92, 0.96, 1.0))
    add_area("Top_Soft", (0.0, 0.0, 4.8 * s), (0, 0, center.z), 130, 3.8, (1.0, 1.0, 1.0))

    def make_cam(name, loc, tgt, ortho=True, oscale=None, lens=40.0):
        cd = bpy.data.cameras.new(name)
        if ortho:
            cd.type = 'ORTHO'
            cd.ortho_scale = oscale
        else:
            cd.type = 'PERSP'
            cd.lens = lens
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        col_studio.objects.link(co)
        return co

    # 1. Orthographic Turnaround
    ortho_scale = max(dims.z * 1.16, dims.x * 1.10)
    scene.render.resolution_x = 760
    scene.render.resolution_y = 960
    scene.cycles.samples = 24
    ortho_paths = []
    for vn, loc in [
        ("front", (0.0, -dist, center.z)),
        ("side", (dist, 0.0, center.z)),
        ("back", (0.0, dist, center.z)),
    ]:
        cam = make_cam(f"Cam_{vn}", loc, (0.0, 0.0, center.z), ortho=True, oscale=ortho_scale)
        scene.camera = cam
        op = os.path.join(out_dir, f"{prefix}-{vn}.png")
        scene.render.filepath = op
        bpy.ops.render.render(write_still=True)
        ortho_paths.append(op)
    sheet_path = os.path.join(out_dir, f"{prefix}-orthographic-sheet.png")
    _stitch_horizontal(ortho_paths, sheet_path)

    # 2. 3/4 Front Hero & Rear Launch Views
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 900
    scene.cycles.samples = 28
    cam_f3q = make_cam("Cam_Front3Q", (max_h * 1.08, -max_h * 1.56, center.z + max_h * 0.28),
                       (0.0, 0.0, center.z), ortho=False, lens=40.0)
    scene.camera = cam_f3q
    scene.render.filepath = os.path.join(out_dir, f"{prefix}-front-3q.png")
    bpy.ops.render.render(write_still=True)

    cam_rear = make_cam("Cam_RearLaunch", (max_h * 0.85, max_h * 1.62, center.z + max_h * 0.45),
                        (0.0, 0.0, center.z), ortho=False, lens=38.0)
    scene.camera = cam_rear
    scene.render.filepath = os.path.join(out_dir, f"{prefix}-rear-launch.png")
    bpy.ops.render.render(write_still=True)

    # 3. Color-Coded Joint Map + Posed Action Test (`rig-exploded.png`)
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.cycles.samples = 18
    scene.camera = cam_f3q

    # Backup original materials
    mesh_objs = [o for o in col_mech.all_objects if o.type == 'MESH']
    orig_mats = {o.name: list(o.data.materials) for o in mesh_objs}
    orig_rots = {k: tuple(v.rotation_euler) for k, v in rig_nodes.items()}

    # Color-coded joint map (rest pose)
    for o in mesh_objs:
        jname = o.parent.name if o.parent else o.name
        col_rgba = joint_colors.get(jname, (0.5, 0.5, 0.5, 1.0))
        cm = _make_flat_color_mat(f"_JM_{jname}", col_rgba)
        o.data.materials.clear()
        o.data.materials.append(cm)
    p_map = os.path.join(out_dir, "_tmp_jmap.png")
    scene.render.filepath = p_map
    bpy.ops.render.render(write_still=True)

    # Restore original PBR materials, then pose joints!
    for o in mesh_objs:
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)
    pose_fn(rig_nodes)
    bpy.context.view_layer.update()
    p_pose = os.path.join(out_dir, "_tmp_pose.png")
    scene.render.filepath = p_pose
    bpy.ops.render.render(write_still=True)

    # Restore rest pose!
    for k, rot in orig_rots.items():
        rig_nodes[k].rotation_euler = rot
    bpy.context.view_layer.update()

    rig_out = os.path.join(out_dir, f"{prefix}-rig-exploded.png")
    _stitch_horizontal([p_map, p_pose], rig_out)
    for tmp in (p_map, p_pose):
        if os.path.exists(tmp):
            os.remove(tmp)

    print(f"[mech_rig_utils] Saved full render suite for {prefix} -> {out_dir}")
    return sheet_path
