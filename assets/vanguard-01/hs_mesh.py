"""
hs_mesh.py — True Hard-Surface Polygon Modeling Toolkit for Blender 4.0+

Provides clean quad-based polygonal geometry builders:
  - finish_mesh: smooth shading, auto-smooth, optional SUBSURF + ANGLE BEVEL + WEIGHTED_NORMAL
  - create_loft: multi-station polygonal cross-section loft with edge creasing & cap insets
  - create_revolved: lathed profile around Z/X/Y with clean pole handling
  - create_extruded_plate: chamfered multi-sided plate with optional carved front recess
  - create_slotted_housing: recessed louver/radiator bay with angled slats
  - add_bolt_ring: combined machined hex-bolt ring mesh
  - build_curved_strip: arc-conforming armored strip / visor / curved collar
  - assign_planar_uv: clean planar UV projection for decals (e.g. shoulder "07")
"""

import math
import bmesh
import bpy
from mathutils import Matrix, Vector


def _ensure_crease_layer(bm):
    layer = bm.edges.layers.float.get("crease_edge")
    if layer is None:
        layer = bm.edges.layers.float.new("crease_edge")
    return layer


def _axis_matrix(axis='Z'):
    """Return a 3x3 rotation matrix mapping local +Z to the desired axis."""
    if axis == 'Z':
        return Matrix.Identity(3)
    if axis == '-Z':
        return Matrix.Rotation(math.pi, 3, 'X')
    if axis == 'X':
        return Matrix.Rotation(math.pi * 0.5, 3, 'Y')
    if axis == '-X':
        return Matrix.Rotation(-math.pi * 0.5, 3, 'Y')
    if axis == 'Y':
        return Matrix.Rotation(-math.pi * 0.5, 3, 'X')
    if axis == '-Y':
        return Matrix.Rotation(math.pi * 0.5, 3, 'X')
    return Matrix.Identity(3)


def finish_mesh(
    name,
    bm,
    mat,
    parent=None,
    col=None,
    location=(0.0, 0.0, 0.0),
    rotation=(0.0, 0.0, 0.0),
    auto_smooth_deg=35.0,
    bevel_w=0.004,
    bevel_seg=1,
    bevel_angle=30.0,
    subsurf_lvl=0,
    weighted_normal=True,
    extra_mats=None,
):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(auto_smooth_deg)

    if mat is not None:
        mesh.materials.append(mat)
    if extra_mats:
        for em in extra_mats:
            if em is not None:
                mesh.materials.append(em)

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if col is not None:
        col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent

    if subsurf_lvl and subsurf_lvl > 0:
        sub = obj.modifiers.new("Subsurf", 'SUBSURF')
        sub.levels = subsurf_lvl
        sub.render_levels = subsurf_lvl
        sub.use_creases = True

    if bevel_w and bevel_w > 0.0:
        bev = obj.modifiers.new("Bevel", 'BEVEL')
        bev.limit_method = 'ANGLE'
        bev.angle_limit = math.radians(bevel_angle)
        bev.width = bevel_w
        bev.segments = bevel_seg
        bev.miter_outer = 'MITER_ARC'
        bev.use_clamp_overlap = True
        bev.harden_normals = False
        obj["hs_bevel_mod"] = bev.name

    if weighted_normal:
        wn = obj.modifiers.new("WeightedNormal", 'WEIGHTED_NORMAL')
        wn.mode = 'FACE_AREA'
        wn.weight = 50
        wn.keep_sharp = True

    return obj


def _ring_centroid(pts):
    c = Vector((0.0, 0.0, 0.0))
    for p in pts:
        c += Vector(p)
    return c / max(1, len(pts))


def create_loft(
    name,
    rings,
    mat,
    cap_start=True,
    cap_end=True,
    start_inset=0.08,
    end_inset=0.08,
    crease_rings=None,
    crease_value=0.88,
    crease_cols=None,
    mat_index_fn=None,
    extra_mats=None,
    **finish_kw,
):
    """
    Build a quad-topology mesh by lofting across a sequence of ordered vertex rings.
    rings: list of M rings, each a list of N (x, y, z) tuples.
    crease_rings: dict/set of ring indices to crease (or dict {idx: val}).
    crease_cols: set of column vertex indices whose vertical edge loops get creased.
    """
    assert len(rings) >= 2, f"Loft {name} needs >= 2 rings"
    n = len(rings[0])
    assert n >= 3, f"Loft {name} ring needs >= 3 verts"
    for r in rings:
        assert len(r) == n, f"Loft {name} mismatched ring vertex count"

    bm = bmesh.new()
    crease_layer = _ensure_crease_layer(bm) if (crease_rings or crease_cols) else None

    all_rings = list(rings)
    start_idx_shift = 0

    if cap_start and start_inset > 0.0:
        c0 = _ring_centroid(rings[0])
        inset_r0 = [tuple(Vector(p).lerp(c0, start_inset)) for p in rings[0]]
        all_rings.insert(0, inset_r0)
        start_idx_shift = 1

    if cap_end and end_inset > 0.0:
        c1 = _ring_centroid(rings[-1])
        inset_r1 = [tuple(Vector(p).lerp(c1, end_inset)) for p in rings[-1]]
        all_rings.append(inset_r1)

    bm_rings = []
    for r in all_rings:
        bm_rings.append([bm.verts.new(p) for p in r])

    m = len(bm_rings)
    for ri in range(m - 1):
        r0 = bm_rings[ri]
        r1 = bm_rings[ri + 1]
        for j in range(n):
            jn = (j + 1) % n
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            if mat_index_fn is not None:
                f.material_index = mat_index_fn(ri - start_idx_shift, j, m - 1)

    # Crease horizontal ring loops
    if crease_rings and crease_layer is not None:
        if isinstance(crease_rings, dict):
            cdict = crease_rings
        else:
            cdict = {idx: crease_value for idx in crease_rings}
        for orig_idx, val in cdict.items():
            ri = orig_idx + start_idx_shift
            if 0 <= ri < m:
                ring_v = bm_rings[ri]
                for j in range(n):
                    jn = (j + 1) % n
                    e = bm.edges.get((ring_v[j], ring_v[jn]))
                    if e is not None:
                        e[crease_layer] = val

    # Crease vertical column loops
    if crease_cols and crease_layer is not None:
        for j in crease_cols:
            if 0 <= j < n:
                for ri in range(m - 1):
                    e = bm.edges.get((bm_rings[ri][j], bm_rings[ri + 1][j]))
                    if e is not None:
                        e[crease_layer] = crease_value

    if cap_start:
        f_start = bm.faces.new(list(reversed(bm_rings[0])))
        if mat_index_fn is not None:
            f_start.material_index = mat_index_fn(-999, 0, m - 1)
    if cap_end:
        f_end = bm.faces.new(bm_rings[-1])
        if mat_index_fn is not None:
            f_end.material_index = mat_index_fn(999, 0, m - 1)

    return finish_mesh(name, bm, mat, extra_mats=extra_mats, **finish_kw)


def create_revolved(
    name,
    rz_profile,
    mat,
    segments=20,
    axis='Z',
    close_loop=False,
    cap_start=False,
    cap_end=False,
    crease_profile_indices=None,
    crease_value=0.9,
    **finish_kw,
):
    """
    Lathe a 2D [(r, z), ...] profile around axis ('Z', 'X', 'Y').
    Cleanly collapses r <= 1e-5 points to single pole vertices.
    """
    bm = bmesh.new()
    rot_m = _axis_matrix(axis)
    crease_layer = _ensure_crease_layer(bm) if crease_profile_indices else None

    rings = []
    for (r, z) in rz_profile:
        if r <= 1e-5:
            p = rot_m @ Vector((0.0, 0.0, z))
            rings.append([bm.verts.new(p)])
        else:
            rv = []
            for i in range(segments):
                a = 2.0 * math.pi * i / segments
                p = rot_m @ Vector((r * math.cos(a), r * math.sin(a), z))
                rv.append(bm.verts.new(p))
            rings.append(rv)

    num_p = len(rings)
    pairs = [(i, i + 1) for i in range(num_p - 1)]
    if close_loop and num_p >= 3:
        pairs.append((num_p - 1, 0))

    for i0, i1 in pairs:
        r0 = rings[i0]
        r1 = rings[i1]
        if len(r0) == 1 and len(r1) == 1:
            continue
        elif len(r0) == 1:
            pole = r0[0]
            for j in range(segments):
                jn = (j + 1) % segments
                bm.faces.new((pole, r1[jn], r1[j]))
        elif len(r1) == 1:
            pole = r1[0]
            for j in range(segments):
                jn = (j + 1) % segments
                bm.faces.new((r0[j], r0[jn], pole))
        else:
            for j in range(segments):
                jn = (j + 1) % segments
                bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))

    if crease_profile_indices and crease_layer is not None:
        for idx in crease_profile_indices:
            if 0 <= idx < num_p and len(rings[idx]) == segments:
                rv = rings[idx]
                for j in range(segments):
                    jn = (j + 1) % segments
                    e = bm.edges.get((rv[j], rv[jn]))
                    if e is not None:
                        e[crease_layer] = crease_value

    if cap_start and len(rings[0]) == segments:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end and len(rings[-1]) == segments:
        bm.faces.new(rings[-1])

    return finish_mesh(name, bm, mat, **finish_kw)


def _to_3d_plate(u, v, w, axis='Y', front_sign=-1):
    """Map plate-local (u, v, w) where w runs from -t/2 (back) to +t/2 (front)."""
    ws = w * front_sign
    if axis == 'Y':
        # front_sign=-1 -> front faces -Y (mech front)
        return (u, ws, v)
    if axis == 'X':
        return (ws, u, v)
    if axis == 'Z':
        return (u, v, ws)
    return (u, ws, v)


def create_extruded_plate(
    name,
    poly_2d,
    thickness,
    mat,
    axis='Y',
    front_sign=-1,
    front_scale=0.90,
    back_scale=0.94,
    chamfer_frac=0.18,
    front_shift=(0.0, 0.0),
    recess_front=None,
    mat_recess=None,
    recess_angle_shift=0.0,
    **finish_kw,
):
    """
    Create a chamfered multi-sided armor plate as a 4-slice quad loft along `axis`.
    poly_2d: list of (u, v) tuples in CCW order around plate centroid.
    recess_front: optional (inset_ratio, recess_depth) carving an actual pocket into the front cap.
    mat_recess: optional material assigned to recessed pocket faces.
    """
    bm = bmesh.new()
    cu = sum(p[0] for p in poly_2d) / len(poly_2d)
    cv = sum(p[1] for p in poly_2d) / len(poly_2d)
    ht = thickness * 0.5
    c_body = ht * (1.0 - chamfer_frac * 2.0)

    def scaled_ring(scale, w, shift=(0.0, 0.0)):
        out = []
        for (u, v) in poly_2d:
            su = cu + (u - cu) * scale + shift[0]
            sv = cv + (v - cv) * scale + shift[1]
            out.append(bm.verts.new(_to_3d_plate(su, sv, w, axis=axis, front_sign=front_sign)))
        return out

    # 4 slices: back bevel -> back body -> front body -> front bevel
    r0 = scaled_ring(back_scale, -ht)
    r1 = scaled_ring(1.0, -c_body)
    r2 = scaled_ring(1.0, c_body, shift=(front_shift[0] * 0.35, front_shift[1] * 0.35))
    r3 = scaled_ring(front_scale, ht, shift=front_shift)
    rings = [r0, r1, r2, r3]
    n = len(poly_2d)

    for ri in range(3):
        ra, rb = rings[ri], rings[ri + 1]
        for j in range(n):
            jn = (j + 1) % n
            bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))

    # Back cap
    bm.faces.new(list(reversed(r0)))

    # Front cap (with optional real carved recess!)
    if recess_front is not None:
        inset_ratio, recess_depth = recess_front
        w_rim = ht - recess_angle_shift
        r_lip = scaled_ring(front_scale * (1.0 - inset_ratio), w_rim, shift=front_shift)
        r_bot = scaled_ring(front_scale * (1.0 - inset_ratio * 1.18), ht - recess_depth, shift=front_shift)
        for j in range(n):
            jn = (j + 1) % n
            # Flat front rim border (outer material 0)
            f_rim = bm.faces.new((r3[j], r3[jn], r_lip[jn], r_lip[j]))
            f_rim.material_index = 0
            # Recessed side wall (inner material 1 if provided)
            f_wall = bm.faces.new((r_lip[j], r_lip[jn], r_bot[jn], r_bot[j]))
            f_wall.material_index = 1 if mat_recess is not None else 0
        f_bot = bm.faces.new(r_bot)
        f_bot.material_index = 1 if mat_recess is not None else 0
    else:
        bm.faces.new(r3)

    extra = [mat_recess] if (recess_front is not None and mat_recess is not None) else None
    return finish_mesh(name, bm, mat, extra_mats=extra, **finish_kw)


def create_slotted_housing(
    name,
    width,
    height,
    depth,
    slot_count,
    mat_outer,
    mat_inner,
    mat_slat,
    parent=None,
    col=None,
    location=(0.0, 0.0, 0.0),
    rotation=(0.0, 0.0, 0.0),
    chamfer=0.025,
    border=0.032,
    axis='Y',
    front_sign=1,
    slat_tilt_deg=18.0,
):
    """
    Create a chamfered octagonal housing with a deeply recessed bay and horizontal louver slats.
    Default axis='Y', front_sign=+1 faces rear (+Y, ideal for backpack radiator).
    """
    root = bpy.data.objects.new(name, None)
    root.location = location
    root.rotation_euler = rotation
    if col is not None:
        col.objects.link(root)
    else:
        bpy.context.scene.collection.objects.link(root)
    if parent is not None:
        root.parent = parent

    hw, hh = width * 0.5, height * 0.5
    c = min(chamfer, hw * 0.4, hh * 0.4)
    oct_poly = [
        (-hw + c, -hh),
        (hw - c, -hh),
        (hw, -hh + c),
        (hw, hh - c),
        (hw - c, hh),
        (-hw + c, hh),
        (-hw, hh - c),
        (-hw, -hh + c),
    ]
    inset_r = min(0.28, border / max(hw, hh))
    recess_d = depth * 0.48
    create_extruded_plate(
        f"{name}_Frame",
        oct_poly,
        thickness=depth,
        mat=mat_outer,
        axis=axis,
        front_sign=front_sign,
        front_scale=0.92,
        back_scale=0.96,
        chamfer_frac=0.14,
        recess_front=(inset_r, recess_d),
        mat_recess=mat_inner,
        parent=root,
        col=col,
        bevel_w=0.003,
        bevel_seg=1,
    )

    # Louver slats nested inside the carved recess bay
    bay_w = (width * 0.92) * (1.0 - inset_r * 1.18) - 0.012
    bay_h = (height * 0.92) * (1.0 - inset_r * 1.18) - 0.020
    slat_d = recess_d * 0.72
    slat_h = max(0.008, (bay_h / max(1, slot_count)) * 0.50)

    bm = bmesh.new()
    tilt = math.radians(slat_tilt_deg) * (1 if front_sign >= 0 else -1)
    for i in range(slot_count):
        t = (i + 0.5) / max(1, slot_count)
        vz = -bay_h * 0.5 + t * bay_h
        wy = (depth * 0.5 - recess_d * 0.52) * front_sign
        slat_poly = [
            (-bay_w * 0.5, -slat_h * 0.5),
            (bay_w * 0.5, -slat_h * 0.5),
            (bay_w * 0.5, slat_h * 0.5),
            (-bay_w * 0.5, slat_h * 0.5),
        ]
        # Build beveled fin profile rotated by tilt
        rot_t = Matrix.Rotation(tilt, 3, 'X')
        r_a = []
        r_b = []
        for (su, sv) in slat_poly:
            pa = rot_t @ Vector((su, -slat_d * 0.5, sv)) + Vector((0.0, wy, vz))
            pb = rot_t @ Vector((su, slat_d * 0.5, sv)) + Vector((0.0, wy, vz))
            r_a.append(bm.verts.new(pa))
            r_b.append(bm.verts.new(pb))
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r_a[j], r_a[jn], r_b[jn], r_b[j]))
        bm.faces.new(list(reversed(r_a)))
        bm.faces.new(r_b)

    finish_mesh(
        f"{name}_Louvers",
        bm,
        mat_slat,
        parent=root,
        col=col,
        bevel_w=0.0015,
        bevel_seg=1,
        auto_smooth_deg=35.0,
    )
    return root


def add_bolt_ring(
    name,
    radius,
    count,
    bolt_r,
    bolt_h,
    mat,
    axis='X',
    start_angle=0.0,
    double_sided=False,
    spread_offset=0.0,
    **finish_kw,
):
    """Build a single combined mesh of 6-sided machined hex bolts arranged in a ring."""
    bm = bmesh.new()
    rot_m = _axis_matrix(axis)
    sides_list = [1.0, -1.0] if double_sided else [1.0]

    for sgn in sides_list:
        z_base = sgn * spread_offset
        for k in range(count):
            ang = start_angle + 2.0 * math.pi * k / count
            cx = radius * math.cos(ang)
            cy = radius * math.sin(ang)
            rb = []
            rt = []
            for j in range(6):
                ha = math.pi / 3.0 * j + ang
                lx = cx + bolt_r * math.cos(ha)
                ly = cy + bolt_r * math.sin(ha)
                rb.append(bm.verts.new(rot_m @ Vector((lx, ly, z_base))))
                rt.append(bm.verts.new(rot_m @ Vector((lx, ly, z_base + sgn * bolt_h))))
            for j in range(6):
                jn = (j + 1) % 6
                if sgn > 0:
                    bm.faces.new((rb[j], rb[jn], rt[jn], rt[j]))
                else:
                    bm.faces.new((rt[j], rt[jn], rb[jn], rb[j]))
            bm.faces.new(rt if sgn > 0 else list(reversed(rt)))
            bm.faces.new(list(reversed(rb)) if sgn > 0 else rb)

    return finish_mesh(name, bm, mat, bevel_w=0.0, weighted_normal=False, **finish_kw)


def build_curved_strip(
    name,
    arc_pts_xy,
    z_bottom,
    z_top,
    thickness,
    mat,
    taper_ends=0.82,
    **finish_kw,
):
    """
    Build a thick curved band/visor/collar extruded vertically and offset radially along normals.
    arc_pts_xy: ordered list of (x, y) points along the outer curve.
    """
    n = len(arc_pts_xy)
    assert n >= 2
    normals = []
    for i in range(n):
        if i == 0:
            t = Vector((arc_pts_xy[1][0] - arc_pts_xy[0][0], arc_pts_xy[1][1] - arc_pts_xy[0][1]))
        elif i == n - 1:
            t = Vector((arc_pts_xy[-1][0] - arc_pts_xy[-2][0], arc_pts_xy[-1][1] - arc_pts_xy[-2][1]))
        else:
            t = Vector((arc_pts_xy[i + 1][0] - arc_pts_xy[i - 1][0], arc_pts_xy[i + 1][1] - arc_pts_xy[i - 1][1]))
        t.normalize()
        # Outward normal perpendicular to tangent (for -X -> +X arc facing -Y)
        normals.append(Vector((t.y, -t.x)))

    bm = bmesh.new()
    mid_z = 0.5 * (z_bottom + z_top)
    half_h = 0.5 * (z_top - z_bottom)

    outer_bot, outer_top, inner_bot, inner_top = [], [], [], []
    for i, (px, py) in enumerate(arc_pts_xy):
        frac = abs(i / (n - 1) - 0.5) * 2.0  # 0 at center, 1 at ends
        h_s = 1.0 - (1.0 - taper_ends) * (frac ** 2)
        zb = mid_z - half_h * h_s
        zt = mid_z + half_h * h_s
        nx, ny = normals[i].x * thickness, normals[i].y * thickness
        outer_bot.append(bm.verts.new((px, py, zb)))
        outer_top.append(bm.verts.new((px, py, zt)))
        inner_bot.append(bm.verts.new((px - nx, py - ny, zb)))
        inner_top.append(bm.verts.new((px - nx, py - ny, zt)))

    for i in range(n - 1):
        bm.faces.new((outer_bot[i], outer_bot[i + 1], outer_top[i + 1], outer_top[i]))
        bm.faces.new((inner_top[i], inner_top[i + 1], inner_bot[i + 1], inner_bot[i]))
        bm.faces.new((outer_top[i], outer_top[i + 1], inner_top[i + 1], inner_top[i]))
        bm.faces.new((inner_bot[i], inner_bot[i + 1], outer_bot[i + 1], outer_bot[i]))

    bm.faces.new((inner_bot[0], outer_bot[0], outer_top[0], inner_top[0]))
    bm.faces.new((outer_bot[-1], inner_bot[-1], inner_top[-1], outer_top[-1]))

    return finish_mesh(name, bm, mat, **finish_kw)


def assign_planar_uv(
    obj,
    normal_dir,
    u_axis,
    v_axis,
    min_dot=0.62,
    pad=0.10,
    center_filter=None,
    fallback_uv=(0.04, 0.04),
):
    """
    Assign crisp planar UVs to faces whose normal aligns with `normal_dir`.
    Non-matching faces are mapped cleanly to `fallback_uv` (plain painted margin).
    """
    me = obj.data
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    n_dir = Vector(normal_dir).normalized()
    ua = Vector(u_axis).normalized()
    va = Vector(v_axis).normalized()

    matched_polys = []
    for poly in me.polygons:
        if poly.normal.dot(n_dir) >= min_dot:
            if center_filter is None or center_filter(poly.center):
                matched_polys.append(poly)

    if not matched_polys:
        for loop in uv_layer.data:
            loop.uv = fallback_uv
        return

    us, vs = [], []
    for poly in matched_polys:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            us.append(co.dot(ua))
            vs.append(co.dot(va))
    u0, u1 = min(us), max(us)
    v0, v1 = min(vs), max(vs)
    du = max(1e-5, u1 - u0)
    dv = max(1e-5, v1 - v0)

    # Keep aspect ratio centered inside [pad, 1-pad]
    span = max(du, dv)
    u_mid = 0.5 * (u0 + u1)
    v_mid = 0.5 * (v0 + v1)
    scale = (1.0 - 2.0 * pad) / span

    matched_set = {p.index for p in matched_polys}
    for poly in me.polygons:
        if poly.index in matched_set:
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                u = 0.5 + (co.dot(ua) - u_mid) * scale
                v = 0.5 + (co.dot(va) - v_mid) * scale
                uv_layer.data[li].uv = (u, v)
        else:
            for li in poly.loop_indices:
                uv_layer.data[li].uv = fallback_uv
