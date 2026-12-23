"""Procedural Organic Tree & Bush Generator for Blender 5.3 (pure Blender built-ins + Python).
Zero cones, zero icospheres!
- Trunks, flared roots & multi-level branching boughs built from 3D skeletons + Skin + Subdivision Surface.
- Canopy foliage built from curved 2x2 Alpha-Card leaf clusters with dark-interior -> sunlit-tip vertex colors.
"""

import math
import random
import bmesh
import bpy
import mathutils
from mathutils import Vector


def _add_branch_skeleton_recursive(
    bm: bmesh.types.BMesh,
    start_v: bmesh.types.BMVert,
    direction: Vector,
    length: float,
    radius: float,
    depth: int,
    max_depth: int,
    rng: random.Random,
    radii_map: dict,
    foliage_anchors: list,
):
    """Recursively grow tapered organic branch segments and record leaf-cluster anchor points."""
    segs = 3 if depth == 0 else 2
    cur_v = start_v
    cur_dir = direction.normalized()
    cur_r = radius
    seg_len = length / segs

    for s in range(segs):
        t = (s + 1) / segs
        # Subtle organic bend & upward phototropism
        jitter = Vector((rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), rng.uniform(0.02, 0.16)))
        cur_dir = (cur_dir + jitter * (0.45 + 0.25 * depth)).normalized()
        next_pos = cur_v.co + cur_dir * seg_len
        next_v = bm.verts.new(next_pos)
        bm.edges.new((cur_v, next_v))
        next_r = max(0.018, cur_r * (0.76 if depth == 0 else 0.72))
        radii_map[next_v] = next_r

        # Record foliage anchor along upper secondary & tertiary twigs
        if depth >= 1 and (s == segs - 1 or depth >= max_depth):
            foliage_anchors.append((next_pos.copy(), cur_dir.copy(), next_r))

        cur_v = next_v
        cur_r = next_r

    if depth >= max_depth:
        foliage_anchors.append((cur_v.co.copy(), cur_dir.copy(), cur_r))
        return

    # Spawn child branches radiating around the parent direction
    child_count = rng.randint(4, 5) if depth == 0 else rng.randint(2, 3)
    base_yaw = rng.uniform(0.0, math.tau)
    for ci in range(child_count):
        yaw = base_yaw + (ci / child_count) * math.tau + rng.uniform(-0.35, 0.35)
        spread = rng.uniform(0.50, 0.82) if depth == 0 else rng.uniform(0.45, 0.78)
        elev = rng.uniform(0.42, 0.78) if depth == 0 else rng.uniform(0.28, 0.68)
        child_dir = Vector((math.cos(yaw) * spread, math.sin(yaw) * spread, elev)).normalized()
        child_dir = (child_dir * 0.78 + cur_dir * 0.22).normalized()
        child_len = length * rng.uniform(0.56, 0.74)
        child_r = max(0.022, cur_r * rng.uniform(0.68, 0.82))
        _add_branch_skeleton_recursive(
            bm, cur_v, child_dir, child_len, child_r,
            depth + 1, max_depth, rng, radii_map, foliage_anchors
        )


def _append_curved_leaf_card(
    bm: bmesh.types.BMesh,
    uv_layer,
    vcol_layer,
    center: Vector,
    normal_dir: Vector,
    size: float,
    roll: float,
    bend: float,
    tint_rgb,
):
    """Add a gently arched 2x2 alpha-card quad cluster with UV and vertex-color shading."""
    n = normal_dir.normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.92 else Vector((1, 0, 0))
    right = n.cross(ref).normalized()
    up = right.cross(n).normalized()
    cr, sr = math.cos(roll), math.sin(roll)
    r2 = right * cr + up * sr
    u2 = -right * sr + up * cr

    grid = []
    for iy in range(3):
        v = iy / 2.0
        row = []
        for ix in range(3):
            u = ix / 2.0
            lx = (u - 0.5) * size
            ly = (v - 0.38) * size
            lz = -bend * ((u - 0.5) ** 2 + (v - 0.5) ** 2) * size * 1.45
            pos = center + r2 * lx + u2 * ly + n * lz
            row.append((bm.verts.new(pos), (u, v)))
        grid.append(row)

    rgba = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
    for iy in range(2):
        for ix in range(2):
            v00, uv00 = grid[iy][ix]
            v10, uv10 = grid[iy][ix + 1]
            v11, uv11 = grid[iy + 1][ix + 1]
            v01, uv01 = grid[iy + 1][ix]
            f = bm.faces.new((v00, v10, v11, v01))
            f.smooth = True
            for loop, uv in zip(f.loops, (uv00, uv10, uv11, uv01)):
                loop[uv_layer].uv = uv
                loop[vcol_layer] = rgba


def create_organic_tree(
    name: str,
    location: Vector,
    height: float = 3.0,
    seed: int = 1,
    bark_mat: bpy.types.Material = None,
    leaf_mat: bpy.types.Material = None,
    card_density: float = 1.0,
    collection=None,
):
    """Build one organic branched tree at `location` (exact terrain contact with flared buried roots).
    Returns (trunk_obj, foliage_obj).
    """
    rng = random.Random(seed)
    bm = bmesh.new()
    radii_map = {}
    foliage_anchors = []

    base_r = height * rng.uniform(0.056, 0.068)
    trunk_h = height * rng.uniform(0.28, 0.35)

    # Root collar vertex right at ground contact so roots grip organically without protruding
    root_hub = bm.verts.new(Vector((0.0, 0.0, 0.04)))
    radii_map[root_hub] = base_r * 1.18

    # 4-5 Tight tapered surface roots diving cleanly into terrain slope (-0.42m below local origin)
    root_count = rng.randint(4, 5)
    root_yaw0 = rng.uniform(0.0, math.tau)
    for ri in range(root_count):
        ang = root_yaw0 + (ri / root_count) * math.tau + rng.uniform(-0.28, 0.28)
        ca, sa = math.cos(ang), math.sin(ang)
        r_mid = bm.verts.new(Vector((ca * base_r * 1.65, sa * base_r * 1.65, -0.05)))
        r_end = bm.verts.new(Vector((ca * base_r * 2.45, sa * base_r * 2.45, -0.45)))
        bm.edges.new((root_hub, r_mid))
        bm.edges.new((r_mid, r_end))
        radii_map[r_mid] = base_r * 0.52
        radii_map[r_end] = base_r * 0.22

    # Recursive trunk -> primary boughs -> secondary branches
    lean = Vector((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), 1.0)).normalized()
    _add_branch_skeleton_recursive(
        bm, root_hub, lean, trunk_h, base_r,
        depth=0, max_depth=2, rng=rng, radii_map=radii_map, foliage_anchors=foliage_anchors
    )

    # Create skeleton mesh & assign Skin radii before converting
    me_skel = bpy.data.meshes.new(f"{name}_Trunk")
    bm.verts.ensure_lookup_table()
    # Map vertex index -> radius
    idx_radii = [radii_map.get(v, 0.04) for v in bm.verts]
    bm.to_mesh(me_skel)
    bm.free()

    trunk_obj = bpy.data.objects.new(f"{name}_Trunk", me_skel)
    target_col = collection if collection is not None else bpy.context.scene.collection
    target_col.objects.link(trunk_obj)
    trunk_obj.location = location
    if bark_mat is not None:
        me_skel.materials.append(bark_mat)

    # Apply Skin + Subdivision Surface modifiers for organic cylindrical bark geometry
    bpy.ops.object.select_all(action="DESELECT")
    trunk_obj.select_set(True)
    bpy.context.view_layer.objects.active = trunk_obj

    skin = trunk_obj.modifiers.new(name="Skin", type="SKIN")
    skin.use_smooth_shade = True
    skin.branch_smoothing = 0.45

    skin_layer = trunk_obj.data.skin_vertices[0].data
    for i, r in enumerate(idx_radii):
        skin_layer[i].radius = (r, r)
    skin_layer[0].use_root = True

    sub = trunk_obj.modifiers.new(name="Subsurf", type="SUBSURF")
    sub.levels = 1
    sub.render_levels = 1

    bpy.ops.object.convert(target="MESH")
    trunk_obj.data.polygons.foreach_set("use_smooth", [True] * len(trunk_obj.data.polygons))

    # Generate simple cylindrical/box UVs on trunk so bark texture tiles cleanly
    bm_uv = bmesh.new()
    bm_uv.from_mesh(trunk_obj.data)
    uv_l = bm_uv.loops.layers.uv.verify()
    for f in bm_uv.faces:
        for loop in f.loops:
            co = loop.vert.co
            ang = math.atan2(co.y, co.x) / math.tau + 0.5
            loop[uv_l].uv = (ang * 2.0, co.z * 0.85)
    bm_uv.to_mesh(trunk_obj.data)
    bm_uv.free()

    # Build layered curved Alpha-Card canopy around the recorded branch tips!
    bm_fol = bmesh.new()
    uv_f = bm_fol.loops.layers.uv.new("UVMap")
    vc_f = bm_fol.loops.layers.color.new("Col")

    if foliage_anchors:
        crown_center = sum((a[0] for a in foliage_anchors), Vector((0, 0, 0))) / len(foliage_anchors)
        max_rad = max(0.5, max((a[0] - crown_center).length for a in foliage_anchors))
    else:
        crown_center = Vector((0, 0, height * 0.72))
        max_rad = height * 0.35

    sun_dir = Vector((-0.48, 0.36, 0.80)).normalized()
    cards_per_anchor = max(3, int(round(3.8 * card_density)))

    for anchor_pos, b_dir, _ in foliage_anchors:
        for ci in range(cards_per_anchor):
            offset = Vector((
                rng.uniform(-0.36, 0.36),
                rng.uniform(-0.36, 0.36),
                rng.uniform(-0.30, 0.26),
            )) * (height / 2.8)
            pos = anchor_pos + offset
            rel = pos - crown_center
            dist_norm = min(1.0, rel.length / max_rad)
            out_dir = rel.normalized() if rel.length > 0.05 else Vector((0, 0, 1))
            card_normal = (out_dir * 0.65 + Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), 0.45))).normalized()

            # Color gradient: darker cool shadow interior -> warmer sunlit golden-olive exterior!
            sun_lit = max(0.0, min(1.0, card_normal.dot(sun_dir) * 0.5 + 0.5))
            h_norm = max(0.0, min(1.0, (pos.z - crown_center.z) / max_rad * 0.5 + 0.5))
            warmth = 0.45 * dist_norm + 0.35 * h_norm + 0.20 * sun_lit

            # Subtle autumn-olive/forest palette variety per tree
            hue_shift = (seed % 5 - 2) * 0.03
            tint = (
                max(0.22, min(1.02, 0.30 + 0.62 * warmth + hue_shift + rng.uniform(-0.05, 0.05))),
                max(0.30, min(1.05, 0.40 + 0.56 * warmth + rng.uniform(-0.05, 0.05))),
                max(0.22, min(0.80, 0.28 + 0.30 * warmth - hue_shift * 0.5 + rng.uniform(-0.04, 0.04))),
            )
            card_size = height * rng.uniform(0.28, 0.40) * (0.88 + 0.24 * (1.0 - dist_norm))
            _append_curved_leaf_card(
                bm_fol, uv_f, vc_f, pos, card_normal,
                size=card_size, roll=rng.uniform(-1.2, 1.2), bend=0.28, tint_rgb=tint
            )

    me_fol = bpy.data.meshes.new(f"{name}_Foliage")
    bm_fol.normal_update()
    bm_fol.to_mesh(me_fol)
    bm_fol.free()

    fol_obj = bpy.data.objects.new(f"{name}_Foliage", me_fol)
    target_col.objects.link(fol_obj)
    fol_obj.location = location
    if leaf_mat is not None:
        me_fol.materials.append(leaf_mat)

    return trunk_obj, fol_obj


def append_valley_bush_to_bmeshes(
    bm_wood: bmesh.types.BMesh,
    bm_fol: bmesh.types.BMesh,
    uv_fol,
    vcol_fol,
    location: Vector,
    radius: float = 0.55,
    seed: int = 1,
    card_count: int = 24,
):
    """Append an organic woody-stem + curved Alpha-Card bush directly into merged valley bush bmeshes."""
    rng = random.Random(seed)
    # 5 short branching woody stems at the core
    for bi in range(5):
        ang = (bi / 5.0) * math.tau + rng.uniform(-0.3, 0.3)
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = location + Vector((0, 0, -0.06))
        p1 = location + Vector((ca * radius * 0.42, sa * radius * 0.42, radius * 0.35))
        # Tapered woody twig prism (6-sided)
        dir_v = (p1 - p0).normalized()
        ref = Vector((0, 0, 1)) if abs(dir_v.z) < 0.9 else Vector((1, 0, 0))
        u_ax = dir_v.cross(ref).normalized()
        v_ax = dir_v.cross(u_ax).normalized()
        r0, r1 = radius * 0.045, radius * 0.018
        ring0, ring1 = [], []
        for s in range(6):
            sa_i = (s / 6.0) * math.tau
            off = u_ax * math.cos(sa_i) + v_ax * math.sin(sa_i)
            ring0.append(bm_wood.verts.new(p0 + off * r0))
            ring1.append(bm_wood.verts.new(p1 + off * r1))
        for s in range(6):
            s1 = (s + 1) % 6
            f = bm_wood.faces.new((ring0[s], ring0[s1], ring1[s1], ring1[s]))
            f.smooth = True

    # Layered curved leaf cards radiating from core outward
    for i in range(card_count):
        phi = i * 2.3999632 + rng.uniform(-0.2, 0.2)
        t = (i + 0.5) / card_count
        z_norm = 1.0 - t * 0.85
        ring_r = math.sqrt(max(0.02, 1.0 - z_norm * z_norm))
        r_xy = radius * (0.22 + 0.58 * ring_r) * rng.uniform(0.85, 1.15)
        pos = location + Vector((
            math.cos(phi) * r_xy,
            math.sin(phi) * r_xy,
            0.05 + z_norm * radius * 0.68,
        ))
        ndir = Vector((math.cos(phi) * ring_r, math.sin(phi) * ring_r, max(0.20, z_norm * 0.72))).normalized()
        warmth = max(0.0, min(1.0, z_norm * 0.75 + 0.25))
        tint = (
            0.46 + 0.52 * warmth + rng.uniform(-0.06, 0.06),
            0.56 + 0.44 * warmth + rng.uniform(-0.06, 0.06),
            0.42 + 0.24 * warmth + rng.uniform(-0.04, 0.04),
        )
        _append_curved_leaf_card(
            bm_fol, uv_fol, vcol_fol, pos, ndir,
            size=radius * rng.uniform(0.54, 0.78),
            roll=rng.uniform(-1.0, 1.0), bend=0.26, tint_rgb=tint
        )
