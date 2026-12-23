"""Shared Blender 5.3 Hard-Surface Kitbashing, Procedural Steampunk Weathering & Cycles PBR Baking Library.
Designed for clean Godot 4 glTF 2.0 exports (+Y up, packed ORM [R=AO, G=Roughness, B=Metallic] + Albedo + Normal).
"""

import math
import os
import bmesh
import bpy
import mathutils
from mathutils import Matrix, Vector


# ==============================================================================
# SCENE / OBJECT UTILITIES
# ==============================================================================

def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)


def set_smooth_shading(obj: bpy.types.Object) -> None:
    if obj.type != "MESH" or not obj.data.polygons:
        return
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.update()


def apply_bevel_and_weighted_normals(
    obj: bpy.types.Object,
    bevel_width: float = 0.008,
    segments: int = 2,
    angle_limit_deg: float = 32.0,
    apply_modifiers: bool = True,
) -> None:
    """Apply Bevel (2-3 segments) + Shade Smooth + Weighted Normal so hard-surface edges catch light cleanly."""
    if obj.type != "MESH":
        return
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    bev = obj.modifiers.new(name="Bevel", type="BEVEL")
    bev.width = bevel_width
    bev.segments = segments
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(angle_limit_deg)
    bev.use_clamp_overlap = True
    bev.miter_outer = "MITER_ARC"

    set_smooth_shading(obj)

    wn = obj.modifiers.new(name="WeightedNormal", type="WEIGHTED_NORMAL")
    wn.keep_sharp = True
    wn.weight = 60

    if apply_modifiers:
        bpy.ops.object.convert(target="MESH")
    obj.select_set(False)


def create_mesh_object(name: str, bm: bmesh.types.BMesh, material=None, collection=None) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    target_col = collection if collection is not None else bpy.context.scene.collection
    target_col.objects.link(obj)
    if material is not None:
        me.materials.append(material)
    return obj


def join_objects(objs: list, name: str, collection=None) -> bpy.types.Object:
    """Safely join a list of mesh objects into one single object with applied transforms."""
    valid = [o for o in objs if o is not None and o.type == "MESH" and len(o.data.vertices) > 0]
    if not valid:
        raise RuntimeError(f"join_objects({name}): empty object list")

    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if len(valid) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    joined.data.name = name
    if collection is not None and collection not in joined.users_collection:
        collection.objects.link(joined)
        for c in list(joined.users_collection):
            if c != collection:
                c.objects.unlink(joined)
    return joined


# ==============================================================================
# HARD-SURFACE KITBASHING GEOMETRY HELPERS (NO BARE PRIMITIVES)
# ==============================================================================

def bm_add_box(bm: bmesh.types.BMesh, size_xyz, center=(0, 0, 0), rot_euler=(0, 0, 0), mat_idx=0):
    """Add a scaled & positioned box to a bmesh, assigning material_index."""
    sx, sy, sz = size_xyz
    mat = Matrix.Translation(center) @ mathutils.Euler(rot_euler, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True
    return ret["verts"]


def bm_add_cylinder(
    bm: bmesh.types.BMesh,
    radius_bottom: float,
    radius_top: float,
    depth: float,
    segments: int = 16,
    center=(0, 0, 0),
    rot_euler=(0, 0, 0),
    mat_idx: int = 0,
    cap_ends: bool = True,
):
    mat = Matrix.Translation(center) @ mathutils.Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=radius_bottom,
        radius2=radius_top,
        depth=depth,
        matrix=mat,
    )
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True
    return ret["verts"]


def bm_add_uv_sphere(
    bm: bmesh.types.BMesh,
    radius: float,
    center=(0, 0, 0),
    scale_xyz=(1.0, 1.0, 1.0),
    u_segments: int = 16,
    v_segments: int = 10,
    mat_idx: int = 0,
):
    mat = Matrix.Translation(center) @ Matrix.Diagonal((scale_xyz[0], scale_xyz[1], scale_xyz[2], 1.0))
    ret = bmesh.ops.create_uvsphere(bm, u_segments=u_segments, v_segments=v_segments, radius=radius, matrix=mat)
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True
    return ret["verts"]


def bm_add_torus(
    bm: bmesh.types.BMesh,
    major_r: float,
    minor_r: float,
    major_seg: int = 24,
    minor_seg: int = 10,
    center=(0, 0, 0),
    rot_euler=(0, 0, 0),
    mat_idx: int = 0,
):
    """Build a smooth torus ring (flange ring, handwheel rim, collar molding)."""
    mat = Matrix.Translation(center) @ mathutils.Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    rings = []
    for i in range(major_seg):
        theta = (i / major_seg) * math.tau
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(minor_seg):
            phi = (j / minor_seg) * math.tau
            cp, sp = math.cos(phi), math.sin(phi)
            r = major_r + minor_r * cp
            co = mat @ Vector((r * ct, r * st, minor_r * sp))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(major_seg):
        r0 = rings[i]
        r1 = rings[(i + 1) % major_seg]
        for j in range(minor_seg):
            j1 = (j + 1) % minor_seg
            f = bm.faces.new((r0[j], r1[j], r1[j1], r0[j1]))
            f.material_index = mat_idx
            f.smooth = True


def bm_add_rivet_ring(
    bm: bmesh.types.BMesh,
    radius: float,
    z: float,
    count: int = 12,
    rivet_r: float = 0.010,
    axis: str = "Z",
    center=(0, 0, 0),
    mat_idx: int = 0,
    hex_bolt: bool = False,
):
    """Place an array of rivets or hex bolt heads around a ring."""
    cx, cy, cz = center
    segs = 6 if hex_bolt else 8
    for i in range(count):
        ang = (i / count) * math.tau
        if axis == "Z":
            px = cx + math.cos(ang) * radius
            py = cy + math.sin(ang) * radius
            pz = cz + z
            if hex_bolt:
                bm_add_cylinder(bm, rivet_r, rivet_r * 0.9, rivet_r * 1.1, segments=segs, center=(px, py, pz), mat_idx=mat_idx)
            else:
                bm_add_uv_sphere(bm, rivet_r, center=(px, py, pz), scale_xyz=(1.0, 1.0, 0.72), u_segments=8, v_segments=5, mat_idx=mat_idx)
        elif axis == "RADIAL_Z":
            # Rivets protruding radially outward from a vertical cylinder wall at height z
            px = cx + math.cos(ang) * radius
            py = cy + math.sin(ang) * radius
            pz = cz + z
            bm_add_uv_sphere(bm, rivet_r, center=(px, py, pz), scale_xyz=(1.0, 1.0, 0.9), u_segments=8, v_segments=5, mat_idx=mat_idx)
        elif axis == "Y":
            px = cx + math.cos(ang) * radius
            py = cy + z
            pz = cz + math.sin(ang) * radius
            bm_add_cylinder(bm, rivet_r, rivet_r * 0.9, rivet_r * 1.1, segments=segs, center=(px, py, pz), rot_euler=(math.pi * 0.5, 0, 0), mat_idx=mat_idx)


def bm_add_rivet_line(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    count: int = 5,
    rivet_r: float = 0.008,
    mat_idx: int = 0,
):
    """Place an even line of dome rivets between p0 and p1."""
    for i in range(count):
        t = i / max(count - 1, 1)
        pos = p0.lerp(p1, t)
        bm_add_uv_sphere(bm, rivet_r, center=tuple(pos), u_segments=7, v_segments=4, mat_idx=mat_idx)


def bm_add_swept_pipe(
    bm: bmesh.types.BMesh,
    points: list,
    radius: float,
    segments: int = 12,
    mat_idx: int = 0,
    flange_indices=(),
    flange_mat_idx: int = None,
    add_flange_bolts: bool = True,
):
    """Sweep a smooth circular tube along a 3D polyline, with optional bolted pipe flanges at joints."""
    if len(points) < 2:
        return
    pts = [Vector(p) for p in points]
    rings = []
    prev_n = None
    for idx, p in enumerate(pts):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[idx] - pts[idx - 1]).normalized()
            t2 = (pts[idx + 1] - pts[idx]).normalized()
            tang = (t1 + t2)
            tang = tang.normalized() if tang.length > 1e-4 else t1

        if prev_n is None:
            ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            n = tang.cross(ref).normalized()
        else:
            n = (prev_n - tang * prev_n.dot(tang))
            if n.length < 1e-4:
                ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
                n = tang.cross(ref).normalized()
            else:
                n.normalize()
        b = tang.cross(n).normalized()
        prev_n = n

        ring = []
        for s in range(segments):
            ang = (s / segments) * math.tau
            offset = (n * math.cos(ang) + b * math.sin(ang)) * radius
            ring.append(bm.verts.new(p + offset))
        rings.append((ring, tang, n, b))

    for i in range(len(rings) - 1):
        r0 = rings[i][0]
        r1 = rings[i + 1][0]
        for s in range(segments):
            s1 = (s + 1) % segments
            f = bm.faces.new((r0[s], r1[s], r1[s1], r0[s1]))
            f.material_index = mat_idx
            f.smooth = True

    # End caps
    f0 = bm.faces.new(list(reversed(rings[0][0])))
    f0.material_index = mat_idx
    f1 = bm.faces.new(rings[-1][0])
    f1.material_index = mat_idx

    # Optional bolted flanges
    fmat = flange_mat_idx if flange_mat_idx is not None else mat_idx
    for fi in flange_indices:
        if 0 <= fi < len(pts):
            _, tang, n, b = rings[fi]
            # Build orientation matrix where local Z = tang
            rot_m = Matrix((
                (n.x, b.x, tang.x, 0.0),
                (n.y, b.y, tang.y, 0.0),
                (n.z, b.z, tang.z, 0.0),
                (0.0, 0.0, 0.0, 1.0),
            ))
            fl_r = radius * 1.52
            fl_t = max(radius * 0.45, 0.014)
            m = Matrix.Translation(pts[fi]) @ rot_m
            ret = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=max(segments, 12),
                radius1=fl_r, radius2=fl_r, depth=fl_t, matrix=m
            )
            verts = set(ret["verts"])
            for f in bm.faces:
                if all(v in verts for v in f.verts):
                    f.material_index = fmat
                    f.smooth = True
            if add_flange_bolts:
                bolt_r = max(radius * 0.17, 0.005)
                for bi in range(6):
                    bang = (bi / 6.0) * math.tau
                    b_pos = pts[fi] + (n * math.cos(bang) + b * math.sin(bang)) * (radius * 1.28)
                    for side in (-0.55, 0.55):
                        bm_pos = b_pos + tang * (fl_t * side)
                        bm_add_uv_sphere(bm, bolt_r, center=tuple(bm_pos), u_segments=6, v_segments=4, mat_idx=fmat)


def bm_add_layered_pedestal(
    bm: bmesh.types.BMesh,
    size_xy,
    total_height: float,
    center_xy=(0.0, 0.0),
    z_base: float = 0.0,
    mat_base: int = 0,
    mat_body: int = 0,
    mat_crown: int = 0,
    rot_z: float = 0.0,
):
    """3-layer architectural block: Stepped Sockel + Main Body + Overhanging Coping Crown."""
    w, d = size_xy
    cx, cy = center_xy
    h_sockel = total_height * 0.22
    h_crown = total_height * 0.16
    h_body = total_height - h_sockel - h_crown

    bm_add_box(bm, (w * 1.08, d * 1.08, h_sockel), center=(cx, cy, z_base + h_sockel * 0.5), rot_euler=(0, 0, rot_z), mat_idx=mat_base)
    bm_add_box(bm, (w, d, h_body), center=(cx, cy, z_base + h_sockel + h_body * 0.5), rot_euler=(0, 0, rot_z), mat_idx=mat_body)
    bm_add_box(bm, (w * 1.10, d * 1.10, h_crown), center=(cx, cy, z_base + h_sockel + h_body + h_crown * 0.5), rot_euler=(0, 0, rot_z), mat_idx=mat_crown)


# ==============================================================================
# PROCEDURAL STEAMPUNK PBR MATERIALS (AO + MULTIFRACTAL NOISE + EDGE WEAR)
# ==============================================================================

def _set_input(node, names, value):
    for n in (names if isinstance(names, (list, tuple)) else [names]):
        if n in node.inputs:
            node.inputs[n].default_value = value
            return


def _srgb_to_linear_rgb(rgb) -> tuple:
    """Convert perceptual sRGB color (0..1) into scene-linear RGB for Blender shader nodes."""
    out = []
    for c in rgb[:3]:
        c = max(0.0, min(1.0, float(c)))
        if c <= 0.04045:
            out.append(c / 12.92)
        else:
            out.append(((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def make_steampunk_procedural_material(
    name: str,
    base_color=(0.35, 0.35, 0.35),
    crevice_color=(0.10, 0.09, 0.08),
    edge_color=None,
    metallic: float = 0.0,
    roughness_base: float = 0.80,
    roughness_var: float = 0.12,
    noise_scale: float = 12.0,
    bump_strength: float = 0.18,
    ao_distance: float = 0.28,
    patina_color=None,
    patina_strength: float = 0.0,
    emission_color=None,
    emission_strength: float = 0.0,
    wood_stretch: tuple = None,
) -> bpy.types.Material:
    """Create a rich Cycles procedural shader using Ambient Occlusion + Multifractal Noise + ColorRamp + Pointiness.
    All color arguments are specified in perceptual sRGB and automatically converted to scene-linear!
    """
    base_color = _srgb_to_linear_rgb(base_color)
    crevice_color = _srgb_to_linear_rgb(crevice_color)
    if edge_color is not None:
        edge_color = _srgb_to_linear_rgb(edge_color)
    if patina_color is not None:
        patina_color = _srgb_to_linear_rgb(patina_color)
    if emission_color is not None:
        emission_color = _srgb_to_linear_rgb(emission_color)
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (580, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Texture coordinates (Object space for seamless 3D procedural patterns)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-950, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-760, 0)
    if wood_stretch is not None:
        mapping.inputs["Scale"].default_value = wood_stretch
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    # Primary Multifractal Noise (Blender 5.3 unified Noise/Musgrave node)
    noise_main = nt.nodes.new("ShaderNodeTexNoise")
    noise_main.location = (-520, 120)
    noise_main.noise_type = "MULTIFRACTAL"
    noise_main.inputs["Scale"].default_value = noise_scale
    noise_main.inputs["Detail"].default_value = 7.0
    noise_main.inputs["Roughness"].default_value = 0.62
    nt.links.new(mapping.outputs["Vector"], noise_main.inputs["Vector"])

    # Secondary fine grain noise
    noise_fine = nt.nodes.new("ShaderNodeTexNoise")
    noise_fine.location = (-520, -140)
    noise_fine.inputs["Scale"].default_value = noise_scale * 4.5
    noise_fine.inputs["Detail"].default_value = 5.0
    noise_fine.inputs["Roughness"].default_value = 0.55
    nt.links.new(mapping.outputs["Vector"], noise_fine.inputs["Vector"])

    # Ambient Occlusion node for dark joints / recessed contact grime
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-520, 380)
    ao.samples = 6
    ao.inputs["Distance"].default_value = ao_distance

    # ColorRamp on AO to tighten crevice darkening
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.location = (-260, 380)
    ao_ramp.color_ramp.elements[0].position = 0.15
    ao_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.85
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    # Base variation ramp between slightly darker & lighter base_color
    var_ramp = nt.nodes.new("ShaderNodeValToRGB")
    var_ramp.location = (-260, 120)
    var_ramp.color_ramp.elements[0].position = 0.22
    var_ramp.color_ramp.elements[0].color = (
        base_color[0] * 0.78, base_color[1] * 0.78, base_color[2] * 0.78, 1.0
    )
    var_ramp.color_ramp.elements[1].position = 0.78
    var_ramp.color_ramp.elements[1].color = (
        min(1.0, base_color[0] * 1.15), min(1.0, base_color[1] * 1.15), min(1.0, base_color[2] * 1.15), 1.0
    )
    nt.links.new(noise_main.outputs["Fac"], var_ramp.inputs["Fac"])

    # Mix crevice color using AO ramp
    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.location = (20, 260)
    mix_ao.inputs["A"].default_value = (*crevice_color, 1.0)
    nt.links.new(ao_ramp.outputs["Color"], mix_ao.inputs["Factor"])
    nt.links.new(var_ramp.outputs["Color"], mix_ao.inputs["B"])
    cur_color_sock = mix_ao.outputs["Result"]

    # Optional edge wear via Geometry Pointiness (highlights beveled metal rims!)
    if edge_color is not None:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-520, 580)
        pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
        pt_ramp.location = (-260, 580)
        pt_ramp.color_ramp.elements[0].position = 0.515
        pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        pt_ramp.color_ramp.elements[1].position = 0.585
        pt_ramp.color_ramp.elements[1].color = (0.65, 0.65, 0.65, 1.0)
        nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

        mix_edge = nt.nodes.new("ShaderNodeMix")
        mix_edge.data_type = "RGBA"
        mix_edge.location = (220, 340)
        mix_edge.inputs["B"].default_value = (*edge_color, 1.0)
        nt.links.new(pt_ramp.outputs["Color"], mix_edge.inputs["Factor"])
        nt.links.new(cur_color_sock, mix_edge.inputs["A"])
        cur_color_sock = mix_edge.outputs["Result"]

    # Optional patina / rust / moss accumulation in crevices + noise blotches
    patina_mask_sock = None
    if patina_color is not None and patina_strength > 0.001:
        inv_ao = nt.nodes.new("ShaderNodeMath")
        inv_ao.operation = "SUBTRACT"
        inv_ao.location = (-40, 480)
        inv_ao.inputs[0].default_value = 1.0
        nt.links.new(ao_ramp.outputs["Color"], inv_ao.inputs[1])

        pat_mul = nt.nodes.new("ShaderNodeMath")
        pat_mul.operation = "MULTIPLY"
        pat_mul.location = (120, 480)
        nt.links.new(inv_ao.outputs["Value"], pat_mul.inputs[0])
        nt.links.new(noise_main.outputs["Fac"], pat_mul.inputs[1])

        pat_scale = nt.nodes.new("ShaderNodeMath")
        pat_scale.operation = "MULTIPLY"
        pat_scale.use_clamp = True
        pat_scale.location = (260, 480)
        pat_scale.inputs[1].default_value = patina_strength * 2.2
        nt.links.new(pat_mul.outputs["Value"], pat_scale.inputs[0])
        patina_mask_sock = pat_scale.outputs["Value"]

        mix_pat = nt.nodes.new("ShaderNodeMix")
        mix_pat.data_type = "RGBA"
        mix_pat.location = (380, 260)
        mix_pat.inputs["B"].default_value = (*patina_color, 1.0)
        nt.links.new(patina_mask_sock, mix_pat.inputs["Factor"])
        nt.links.new(cur_color_sock, mix_pat.inputs["A"])
        cur_color_sock = mix_pat.outputs["Result"]

    nt.links.new(cur_color_sock, bsdf.inputs["Base Color"])

    # Roughness: base +/- var from noise, and rougher in crevices/patina!
    r_ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_ramp.location = (-20, -40)
    r_lo = max(0.08, roughness_base - roughness_var)
    r_hi = min(0.98, roughness_base + roughness_var)
    r_ramp.color_ramp.elements[0].position = 0.25
    r_ramp.color_ramp.elements[0].color = (r_lo, r_lo, r_lo, 1.0)
    r_ramp.color_ramp.elements[1].position = 0.75
    r_ramp.color_ramp.elements[1].color = (r_hi, r_hi, r_hi, 1.0)
    nt.links.new(noise_fine.outputs["Fac"], r_ramp.inputs["Fac"])

    if patina_mask_sock is not None:
        r_mix = nt.nodes.new("ShaderNodeMix")
        r_mix.data_type = "FLOAT"
        r_mix.location = (320, -40)
        r_mix.inputs["B"].default_value = 0.90
        nt.links.new(patina_mask_sock, r_mix.inputs["Factor"])
        nt.links.new(r_ramp.outputs["Color"], r_mix.inputs["A"])
        nt.links.new(r_mix.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(r_ramp.outputs["Color"], bsdf.inputs["Roughness"])

    # Metallic: crisp metallic surfaces lose metallic sheen where rust/patina sits
    if patina_mask_sock is not None and metallic > 0.1:
        m_mix = nt.nodes.new("ShaderNodeMix")
        m_mix.data_type = "FLOAT"
        m_mix.location = (320, 80)
        m_mix.inputs["A"].default_value = metallic
        m_mix.inputs["B"].default_value = 0.12
        nt.links.new(patina_mask_sock, m_mix.inputs["Factor"])
        nt.links.new(m_mix.outputs["Result"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic

    # Micro Bump -> baked cleanly into Tangent Normal Map
    if bump_strength > 0.001:
        bump_mix = nt.nodes.new("ShaderNodeMath")
        bump_mix.operation = "MULTIPLY_ADD"
        bump_mix.location = (-20, -240)
        bump_mix.inputs[1].default_value = 0.65
        nt.links.new(noise_main.outputs["Fac"], bump_mix.inputs[0])
        nt.links.new(noise_fine.outputs["Fac"], bump_mix.inputs[2])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (280, -240)
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.015
        nt.links.new(bump_mix.outputs["Value"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if emission_color is not None and emission_strength > 0.0:
        _set_input(bsdf, ["Emission Color", "Emission"], (*emission_color, 1.0))
        _set_input(bsdf, ["Emission Strength"], emission_strength)

    return mat


def make_alpha_card_material(
    name: str,
    albedo_path: str,
    normal_path: str = None,
    roughness: float = 0.72,
    use_vertex_color: bool = True,
    alpha_clip: float = 0.42,
) -> bpy.types.Material:
    """Create a glTF/Godot-ready double-sided alpha-card foliage material with vertex-color shading."""
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = alpha_clip

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_input(bsdf, ["Specular IOR Level", "Specular"], 0.22)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 140)
    img_alb = bpy.data.images.load(albedo_path, check_existing=True)
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    tex_alb.image = img_alb

    if use_vertex_color:
        vcol = nt.nodes.new("ShaderNodeVertexColor")
        vcol.location = (-360, 380)
        vcol.layer_name = "Col"
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        mul.location = (-40, 220)
        nt.links.new(tex_alb.outputs["Color"], mul.inputs["A"])
        nt.links.new(vcol.outputs["Color"], mul.inputs["B"])
        nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    nt.links.new(tex_alb.outputs["Alpha"], bsdf.inputs["Alpha"])

    if normal_path and os.path.exists(normal_path):
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.location = (-360, -180)
        img_nrm = bpy.data.images.load(normal_path, check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-40, -180)
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


# ==============================================================================
# CYCLES PBR BAKING PIPELINE (ALBEDO + ORM [R=AO, G=ROUGH, B=METAL] + NORMAL)
# ==============================================================================

def _setup_cycles_bake(samples: int = 16, margin: int = 8) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.render.bake.margin = margin
    scene.render.bake.margin_type = "ADJACENT_FACES"
    scene.render.bake.use_clear = True


def _ensure_gltf_ao_node_group() -> bpy.types.NodeTree:
    """Create the official Blender glTF exporter 'glTF Material Output' group so ORM Red maps to occlusionTexture."""
    group_name = "glTF Material Output"
    if group_name in bpy.data.node_groups:
        return bpy.data.node_groups[group_name]
    ng = bpy.data.node_groups.new(group_name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def _unwrap_smart_uv(obj: bpy.types.Object, island_margin: float = 0.018, angle_limit_deg: float = 62.0) -> None:
    """Generate clean, non-overlapping UVs for baking."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    me = obj.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    me.uv_layers.active_index = 0
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(angle_limit_deg),
        island_margin=island_margin,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.object.mode_set(mode="OBJECT")


def _bake_channel_to_array(obj: bpy.types.Object, res: int, bake_type: str, pass_filter=None) -> "np.ndarray":
    import numpy as np

    img = bpy.data.images.new(f"__tmp_bake_{bake_type}", width=res, height=res, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "sRGB" if bake_type == "DIFFUSE" else "Non-Color"

    # Point every material on obj to an active image node referencing `img`
    temp_nodes = []
    for mat in obj.data.materials:
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node
        temp_nodes.append((nt, node))

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    if bake_type == "DIFFUSE":
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, save_mode="INTERNAL")
    elif bake_type == "NORMAL":
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", save_mode="INTERNAL")
    elif bake_type == "ROUGHNESS":
        bpy.ops.object.bake(type="ROUGHNESS", save_mode="INTERNAL")
    elif bake_type == "AO":
        bpy.ops.object.bake(type="AO", save_mode="INTERNAL")
    elif bake_type == "EMIT":
        bpy.ops.object.bake(type="EMIT", save_mode="INTERNAL")

    px = np.empty(res * res * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    arr = px.reshape((res, res, 4)).copy()

    for nt, node in temp_nodes:
        nt.nodes.remove(node)
    bpy.data.images.remove(img)
    return arr


def _bake_socket_via_emit(obj: bpy.types.Object, res: int, socket_name: str, default_val=0.0):
    """Temporarily route a Principled BSDF input socket (e.g. Base Color, Metallic, Emission) to Emission to bake cleanly."""
    saved_links = []
    temp_emit_nodes = []

    for mat in obj.data.materials:
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if out is None or bsdf is None:
            continue

        orig_links = [(l.from_socket, l.to_socket) for l in out.inputs["Surface"].links]
        saved_links.append((nt, out, orig_links))
        for l in list(out.inputs["Surface"].links):
            nt.links.remove(l)

        emit = nt.nodes.new("ShaderNodeEmission")
        temp_emit_nodes.append((nt, emit))
        sock = bsdf.inputs.get(socket_name)
        if sock is not None and sock.is_linked:
            nt.links.new(sock.links[0].from_socket, emit.inputs["Color"])
        elif sock is not None:
            val = sock.default_value
            if isinstance(val, (float, int)):
                emit.inputs["Color"].default_value = (val, val, val, 1.0)
            else:
                emit.inputs["Color"].default_value = (val[0], val[1], val[2], 1.0)
        else:
            emit.inputs["Color"].default_value = (default_val, default_val, default_val, 1.0)

        # If baking Emission Color, scale by Emission Strength!
        if socket_name in ("Emission Color", "Emission"):
            str_sock = bsdf.inputs.get("Emission Strength")
            if str_sock is not None:
                if str_sock.is_linked:
                    nt.links.new(str_sock.links[0].from_socket, emit.inputs["Strength"])
                else:
                    emit.inputs["Strength"].default_value = str_sock.default_value

        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    arr = _bake_channel_to_array(obj, res, "EMIT")

    for nt, emit in temp_emit_nodes:
        nt.nodes.remove(emit)
    for nt, out, orig_links in saved_links:
        for l in list(out.inputs["Surface"].links):
            nt.links.remove(l)
        for fs, ts in orig_links:
            nt.links.new(fs, ts)

    return arr


def bake_object_to_pbr_material(
    obj: bpy.types.Object,
    tex_prefix: str,
    out_dir: str,
    resolution: int = 1024,
    samples: int = 16,
    bake_emission: bool = False,
    unwrap: bool = True,
    island_margin: float = 0.018,
    ao_bake_distance: float = 0.45,
) -> dict:
    """Bake all procedural materials on `obj` into Albedo + ORM (R=AO, G=Roughness, B=Metallic) + Normal (+ Emission),
    replace `obj`'s material with a single clean glTF-2.0 Principled BSDF material, and save/pack PNG maps.
    """
    import numpy as np

    os.makedirs(out_dir, exist_ok=True)
    if unwrap:
        _unwrap_smart_uv(obj, island_margin=island_margin)

    _setup_cycles_bake(samples=samples, margin=max(6, resolution // 128))

    # Set world AO distance via scene light/world so Cycles AO bake has clean contact depth
    if bpy.context.scene.world is None:
        w = bpy.data.worlds.new("BakeWorld")
        bpy.context.scene.world = w
    bpy.context.scene.world.light_settings.distance = ao_bake_distance if hasattr(bpy.context.scene.world, "light_settings") else 0.45

    # Ensure only this object is visible to Cycles AO bake (or self-occlusion only)
    hidden = []
    for other in bpy.data.objects:
        if other != obj and other.type == "MESH" and not other.hide_render:
            other.hide_render = True
            hidden.append(other)

    try:
        # 1. BaseColor via Emit pass (handles metallic surfaces accurately; 4 samples x 6 AO-node rays = 24 rays/px)
        bpy.context.scene.cycles.samples = max(4, samples // 4)
        albedo_lin = _bake_socket_via_emit(obj, resolution, "Base Color", default_val=0.5)
        # Convert linear -> sRGB for PNG storage
        albedo_rgb = np.clip(albedo_lin[:, :, :3], 0.0, 1.0)
        albedo_srgb = np.where(
            albedo_rgb <= 0.0031308,
            albedo_rgb * 12.92,
            1.055 * np.power(np.maximum(albedo_rgb, 1e-7), 1.0 / 2.4) - 0.055,
        )
        albedo_out = np.ones((resolution, resolution, 4), dtype=np.float32)
        albedo_out[:, :, :3] = np.clip(albedo_srgb, 0.0, 1.0)

        # 2. Cycles AO (full samples), Roughness & Metallic (fast deterministic pass) -> packed ORM texture!
        bpy.context.scene.cycles.samples = samples
        ao_arr = _bake_channel_to_array(obj, resolution, "AO")
        bpy.context.scene.cycles.samples = max(2, samples // 6)
        rough_arr = _bake_channel_to_array(obj, resolution, "ROUGHNESS")
        metal_arr = _bake_socket_via_emit(obj, resolution, "Metallic", default_val=0.0)

        orm_out = np.ones((resolution, resolution, 4), dtype=np.float32)
        orm_out[:, :, 0] = np.clip(ao_arr[:, :, 0], 0.15, 1.0)
        orm_out[:, :, 1] = np.clip(rough_arr[:, :, 0], 0.08, 0.98)
        orm_out[:, :, 2] = np.clip(metal_arr[:, :, 0], 0.0, 1.0)

        # 3. Tangent Normal Map
        bpy.context.scene.cycles.samples = max(2, samples // 6)
        normal_arr = _bake_channel_to_array(obj, resolution, "NORMAL")
        normal_out = np.ones((resolution, resolution, 4), dtype=np.float32)
        normal_out[:, :, :3] = np.clip(normal_arr[:, :, :3], 0.0, 1.0)

        # 4. Optional Emission Map
        emit_path = None
        if bake_emission:
            bpy.context.scene.cycles.samples = 2
            emit_lin = _bake_socket_via_emit(obj, resolution, "Emission Color", default_val=0.0)
            emit_rgb = np.clip(emit_lin[:, :, :3], 0.0, 1.0)
            emit_srgb = np.where(
                emit_rgb <= 0.0031308,
                emit_rgb * 12.92,
                1.055 * np.power(np.maximum(emit_rgb, 1e-7), 1.0 / 2.4) - 0.055,
            )
            emit_out = np.ones((resolution, resolution, 4), dtype=np.float32)
            emit_out[:, :, :3] = np.clip(emit_srgb, 0.0, 1.0)
            emit_path = os.path.join(out_dir, f"{tex_prefix}_emission.png")
            _save_baked_png(emit_path, emit_out, is_srgb=True)
    finally:
        for other in hidden:
            other.hide_render = False

    albedo_path = os.path.join(out_dir, f"{tex_prefix}_albedo.png")
    orm_path = os.path.join(out_dir, f"{tex_prefix}_orm.png")
    normal_path = os.path.join(out_dir, f"{tex_prefix}_normal.png")
    _save_baked_png(albedo_path, albedo_out, is_srgb=True)
    _save_baked_png(orm_path, orm_out, is_srgb=False)
    _save_baked_png(normal_path, normal_out, is_srgb=False)

    # Build final clean glTF-2.0 Principled BSDF material with packed ORM + glTF Material Output AO!
    mat_name = f"MatBaked_{tex_prefix}"
    if mat_name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[mat_name])
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.location = (-360, 260)
    i_alb = bpy.data.images.load(albedo_path, check_existing=False)
    i_alb.colorspace_settings.name = "sRGB"
    i_alb.pack()
    t_alb.image = i_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM -> SeparateColor -> R: glTF Occlusion, G: Roughness, B: Metallic
    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.location = (-360, -20)
    i_orm = bpy.data.images.load(orm_path, check_existing=False)
    i_orm.colorspace_settings.name = "Non-Color"
    i_orm.pack()
    t_orm.image = i_orm

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-40, -20)
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    ao_grp = nt.nodes.new("ShaderNodeGroup")
    ao_grp.node_tree = _ensure_gltf_ao_node_group()
    ao_grp.location = (300, 320)
    nt.links.new(sep.outputs["Red"], ao_grp.inputs["Occlusion"])

    # Normal
    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.location = (-360, -300)
    i_nrm = bpy.data.images.load(normal_path, check_existing=False)
    i_nrm.colorspace_settings.name = "Non-Color"
    i_nrm.pack()
    t_nrm.image = i_nrm

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-40, -300)
    nmap.inputs["Strength"].default_value = 1.0
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    # Optional Emission
    if emit_path:
        t_em = nt.nodes.new("ShaderNodeTexImage")
        t_em.location = (-360, -560)
        i_em = bpy.data.images.load(emit_path, check_existing=False)
        i_em.colorspace_settings.name = "sRGB"
        i_em.pack()
        t_em.image = i_em
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        _set_input(bsdf, ["Emission Strength"], 2.4)

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return {
        "albedo": albedo_path,
        "orm": orm_path,
        "normal": normal_path,
        "emission": emit_path,
        "material": mat,
    }


def _save_baked_png(filepath: str, arr, is_srgb: bool = True) -> None:
    import numpy as np

    h, w, _ = arr.shape
    img = bpy.data.images.new("__save_tmp", width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
    img.pixels.foreach_set(np.clip(arr, 0.0, 1.0).astype(np.float32).ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def export_glb_clean(filepath: str, selected_only: bool = True) -> None:
    """Export clean Godot-4-ready GLB (+Y up, applied transforms, triangulated n-gons for clean tangents, packed PBR)."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    # Triangulate any n-gons (>4 verts) on target meshes so glTF tangent export succeeds cleanly
    targets = list(bpy.context.selected_objects) if selected_only else list(bpy.data.objects)
    for o in targets:
        if o.type == "MESH" and any(len(p.vertices) > 4 for p in o.data.polygons):
            bm = bmesh.new()
            bm.from_mesh(o.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="BEAUTY")
                bm.to_mesh(o.data)
            bm.free()

    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format="GLB",
        use_selection=selected_only,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_vertex_color="ACTIVE",
    )
