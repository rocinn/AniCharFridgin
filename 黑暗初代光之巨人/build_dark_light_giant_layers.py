# -*- coding: utf-8 -*-
"""
黑暗初代光之巨人 · 机械风分层叠片版（Blender 5.3）
- 纯头部，正面对称：直贯中央脊条 + 盾形头冠翼耳 + 大杏仁眼 + V 嘴槽 + 小下巴亮块
- 2D 矢量棱柱拉伸 + 小倒角 + 精确布尔嵌套，层阶清楚、线条简单、FDM 无悬垂
- 保留原白坯与背面自锁磁铁孔；输出 1 份单色一体 STL + 3 份颜色分件 STL（3 个料槽）
"""
from __future__ import annotations

import json
import math
import struct
from collections import Counter
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STL_DIR = HERE / "stl"
CUT_DIR = HERE / "preview_cuts"
BLEND_DIR = HERE / "blender"
PREVIEW_DIR = HERE / "previews"
META_PATH = ROOT / "preview_app" / "model_meta.json"
for d in (STL_DIR, CUT_DIR, BLEND_DIR, PREVIEW_DIR):
    d.mkdir(parents=True, exist_ok=True)

Z_FRONT = 3.9
PX0, PY0 = 236.0, 308.0
X_SLIM = 0.93  # 横向整体收窄 7%，让头部稍瘦一点
SX, SY = 0.0735 * X_SLIM, 0.0578

# 分层高度（绝对 z，正面白坯为 3.9）
Z_G_BASE = 4.75       # 主盔底基层：正面 +0.85
Z_G_CHEEK = 5.02      # 下颌甲片上阶：正面 +1.12
Z_SPINE = 5.38        # 中央直脊：正面 +1.48（最高层）
Z_BEZEL = 5.12        # 银白眼眶框：正面 +1.22
Z_EYE = 4.98          # 暖黄镜片：正面 +1.08（略低于银框）
Z_TRIM = 4.95         # 翼耳细银线
Z_CHIN = 5.12         # 下巴亮块
Z_MOUTH_FLOOR = 4.32  # V 嘴槽底（距原正面 +0.42）


# --------------------------- 纯 Python 二维几何 ---------------------------

def bezier(p0, p1, p2, p3, n=30):
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    p0, p1, p2, p3 = [np.asarray(p, dtype=float) for p in (p0, p1, p2, p3)]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t**2 * p2 + t**3 * p3


def to_mm(poly_px):
    p = np.asarray(poly_px, dtype=float)
    return np.column_stack([(p[:, 0] - PX0) * SX, (PY0 - p[:, 1]) * SY])


def ensure_ccw(poly):
    p = np.asarray(poly, dtype=float)
    area = 0.5 * sum(p[i, 0] * p[(i + 1) % len(p), 1] - p[(i + 1) % len(p), 0] * p[i, 1] for i in range(len(p)))
    return p[::-1].copy() if area < 0 else p


def mirror_px(poly):
    p = np.asarray(poly, dtype=float).copy()
    p[:, 0] = 2 * PX0 - p[:, 0]
    return p


def scale_about(poly, center, factor):
    p = np.asarray(poly, dtype=float)
    c = np.asarray(center, dtype=float)
    return c + factor * (p - c)


# --------------------------- 参考图描线多边形 ---------------------------

# 右半外轮廓：头冠弧面 -> 折线翼耳 -> 外颊甲 -> 下颌尖 -> 底中点
helmet_right = list(bezier((236, 78), (288, 78), (334, 156), (348, 228), 30)) + [
    (423, 282), (414, 322), (395, 416), (374, 425), (367, 447),
]
helmet_right += list(bezier((367, 447), (348, 504), (302, 560), (258, 596), 26))
helmet_right += [(258, 596), (236, 589)]
helmet_left_up = mirror_px(helmet_right[-2:0:-1])
HELMET_POLY = ensure_ccw(to_mm(np.vstack([helmet_right, helmet_left_up])))

EYE_R_PX = np.array([
    *bezier((260, 392), (268, 348), (312, 310), (360, 309), 36),
    *bezier((360, 309), (372, 322), (358, 392), (318, 426), 30),
    *bezier((318, 426), (298, 434), (274, 418), (260, 392), 28),
])
EYE_L_PX = mirror_px(EYE_R_PX)
EYE_CENTER_R = (311.0, 369.0)
EYE_CENTER_L = (2 * PX0 - EYE_CENTER_R[0], EYE_CENTER_R[1])
EYE_R_IN_PX = scale_about(EYE_R_PX, EYE_CENTER_R, 0.86)
EYE_L_IN_PX = scale_about(EYE_L_PX, EYE_CENTER_L, 0.86)

EYE_R_OUT = ensure_ccw(to_mm(EYE_R_PX))
EYE_L_OUT = ensure_ccw(to_mm(EYE_L_PX))
EYE_R_IN = ensure_ccw(to_mm(EYE_R_IN_PX))
EYE_L_IN = ensure_ccw(to_mm(EYE_L_IN_PX))

SPINE = ensure_ccw(to_mm(np.array([(229, 20), (243, 20), (243, 512), (236, 520), (229, 512)], dtype=float)))
MOUTH_CHEVRON = ensure_ccw(to_mm(np.array([
    (158, 506), (236, 530), (314, 506), (302, 534), (236, 544), (170, 534),
], dtype=float)))
CHIN_TAB = ensure_ccw(to_mm(np.array([(218, 560), (254, 560), (250, 582), (222, 582)], dtype=float)))
TRIM_R = ensure_ccw(to_mm(np.array([(374, 319), (406, 317), (407, 325), (375, 327)], dtype=float)))
TRIM_L = ensure_ccw(to_mm(mirror_px(np.array([(374, 319), (406, 317), (407, 325), (375, 327)], dtype=float))))

CHEEK_R = ensure_ccw(to_mm(np.array([(246, 438), (340, 432), (324, 492), (266, 566), (248, 548)], dtype=float)))
CHEEK_L = ensure_ccw(to_mm(mirror_px(np.array([(246, 438), (340, 432), (324, 492), (266, 566), (248, 548)], dtype=float))))


# --------------------------- Blender 建模工具 ---------------------------

def reset_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def recalc_normals(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()


def make_obj(name, verts, faces):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=list(bm.edges))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    return obj


def prism(name, poly, z0, z1):
    raw = np.asarray(poly, dtype=float)
    clean = []
    for pt in raw:
        if not clean or float(np.linalg.norm(pt - clean[-1])) > 1e-4:
            clean.append(pt)
    if len(clean) > 1 and float(np.linalg.norm(clean[0] - clean[-1])) <= 1e-4:
        clean.pop()
    p = ensure_ccw(np.asarray(clean, dtype=float))
    vecs2 = [Vector((float(x), float(y))) for x, y in p]
    tris = tessellate_polygon([vecs2])
    n = len(p)
    verts = [(float(x), float(y), z0) for x, y in p] + [(float(x), float(y), z1) for x, y in p]
    faces = []
    for a, b, c in tris:
        faces.append((int(c), int(b), int(a)))
        faces.append((n + int(a), n + int(b), n + int(c)))
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    return make_obj(name, verts, faces)


def ring_prism(name, outer_poly, inner_poly, z0, z1):
    o = ensure_ccw(outer_poly)
    i = ensure_ccw(inner_poly)
    # 内环与外面顶点数量一致且同源缩放，直接构环
    assert len(o) == len(i), "内外环顶点数需一致"
    n = len(o)
    verts = (
        [(float(x), float(y), z0) for x, y in o]
        + [(float(x), float(y), z0) for x, y in i]
        + [(float(x), float(y), z1) for x, y in o]
        + [(float(x), float(y), z1) for x, y in i]
    )
    ob, ib, ot, it = 0, n, 2 * n, 3 * n
    faces = []
    for k in range(n):
        j = (k + 1) % n
        # 顶环面与底环面
        faces.append((ot + k, ot + j, it + j, it + k))
        faces.append((ob + j, ob + k, ib + k, ib + j))
        # 外壁与内壁
        faces.append((ob + k, ob + j, ot + j, ot + k))
        faces.append((ib + j, ib + k, it + k, it + j))
    return make_obj(name, verts, faces)


def box(name, x0, x1, y0, y1, z0, z1):
    poly = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], dtype=float)
    return prism(name, poly, z0, z1)


def apply_mod(obj, mod):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def bevel(obj, width=0.1, segments=2, angle=0.42):
    # 只给最高平面周边倒角，底面与竖直分色壁保持直角，避免相邻件底倒角交叠
    me = obj.data
    me.update()
    zmax = max(v.co.z for v in me.vertices)
    # 用顶点对索引映射边索引
    vpair_to_edge = {(min(e.vertices[0], e.vertices[1]), max(e.vertices[0], e.vertices[1])): e.index for e in me.edges}
    adj = {e.index: [] for e in me.edges}
    for p in me.polygons:
        for k in range(len(p.vertices)):
            a, b = p.vertices[k], p.vertices[(k + 1) % len(p.vertices)]
            ei = vpair_to_edge[(min(a, b), max(a, b))]
            adj[ei].append(p)
    attr = me.attributes.get("bevel_weight_edge") or me.attributes.new("bevel_weight_edge", "FLOAT", "EDGE")
    for e in me.edges:
        z0 = me.vertices[e.vertices[0]].co.z
        z1 = me.vertices[e.vertices[1]].co.z
        fs = adj[e.index]
        on_top = abs(z0 - zmax) < 1e-4 and abs(z1 - zmax) < 1e-4
        boundary_of_cap = len(fs) == 2 and (
            (abs(fs[0].normal.z) > 0.99 and abs(fs[1].normal.z) < 0.05)
            or (abs(fs[1].normal.z) > 0.99 and abs(fs[0].normal.z) < 0.05)
        )
        attr.data[e.index].value = 1.0 if (on_top and boundary_of_cap) else 0.0
    mod = obj.modifiers.new("TopOnlyBevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "WEIGHT"
    apply_mod(obj, mod)


def bool_op(target, tool, operation):
    bpy.context.view_layer.update()
    mod = target.modifiers.new("Bool_" + operation, "BOOLEAN")
    mod.operation = operation
    mod.solver = "MANIFOLD"
    mod.object = tool
    apply_mod(target, mod)


def dup_obj(obj, name):
    o = obj.copy()
    o.data = obj.data.copy()
    o.name = name
    bpy.context.collection.objects.link(o)
    return o


def import_blank():
    before = set(bpy.context.scene.objects)
    bpy.ops.wm.stl_import(filepath=str(ROOT / "fridge_magnet_blank.stl"))
    objs = [o for o in bpy.context.selected_objects if o not in before]
    obj = objs[0]
    # 确保原点/变换已应用，顶点保持在 z=0..3.9 原坐标
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.select_set(False)
    return obj


def make_material(name, color, metallic, roughness, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if emission is not None:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return mat


def export_stl(obj, filename):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    out_path = Path(filename) if Path(filename).is_absolute() else STL_DIR / filename
    bpy.ops.wm.stl_export(filepath=str(out_path), export_selected_objects=True, ascii_format=False, apply_modifiers=True)
    obj.select_set(False)


# --------------------------- 分层模型构建 ---------------------------

def build_layers():
    reset_scene()
    base_master = import_blank()
    base_master.name = "Original_Blank_Master"

    # ---- 银白嵌层小件（最低 z=3.86，与底座合并；原始件留作枪灰层的布尔扣除刀）----
    silver_inlays = []

    spine = prism("Silver_Spine", SPINE, 3.86, Z_SPINE)
    bevel(spine, 0.07, segments=2, angle=0.45)
    silver_inlays.append(spine)

    bezel_r = ring_prism("Silver_Bezel_R", EYE_R_OUT, EYE_R_IN, 3.86, Z_BEZEL)
    bevel(bezel_r, 0.065, segments=2, angle=0.45)
    bezel_l = ring_prism("Silver_Bezel_L", EYE_L_OUT, EYE_L_IN, 3.86, Z_BEZEL)
    bevel(bezel_l, 0.065, segments=2, angle=0.45)
    silver_inlays.extend([bezel_r, bezel_l])

    chin = prism("Silver_Chin_Tab", CHIN_TAB, 3.86, Z_CHIN)
    bevel(chin, 0.08, segments=2, angle=0.45)
    silver_inlays.append(chin)

    for idx, poly in enumerate((TRIM_R, TRIM_L)):
        tr = prism(f"Silver_Wing_Trim_{idx}", poly, 3.86, Z_TRIM)
        bevel(tr, 0.05, segments=2, angle=0.45)
        silver_inlays.append(tr)

    # ---- 暖黄双眼透镜（底面严格 z=3.90，落在银白底座上）----
    eye_r = prism("Yellow_Eye_R", EYE_R_IN, Z_FRONT, Z_EYE)
    bevel(eye_r, 0.19, segments=3, angle=0.4)
    eye_l = prism("Yellow_Eye_L", EYE_L_IN, Z_FRONT, Z_EYE)
    bevel(eye_l, 0.19, segments=3, angle=0.4)
    yellow_parts = [eye_r, eye_l]

    # ---- 枪灰主盔：底层大轮廓 + 两片下颌层阶甲片 ----
    gun = prism("Gunmetal_Helmet", HELMET_POLY, Z_FRONT, Z_G_BASE)
    bevel(gun, 0.12, segments=2, angle=0.42)

    for idx, poly in enumerate((CHEEK_R, CHEEK_L)):
        ch = prism(f"Gunmetal_Cheek_{idx}", poly, Z_G_BASE - 0.16, Z_G_CHEEK)
        bevel(ch, 0.09, segments=2, angle=0.42)
        bool_op(gun, ch, "UNION")
        bpy.data.objects.remove(ch, do_unlink=True)

    # 枪灰只按独立外轮廓洞一次切穿（洞底伸到 z=3.5 避免共面）：
    # 银框和黄眼一起嵌入眼睛外洞，枪灰不直接碰黄眼，所有切削竖壁互不重合。
    gun_cutters = [
        (EYE_R_OUT, Z_BEZEL + 0.6),
        (EYE_L_OUT, Z_BEZEL + 0.6),
        (SPINE, Z_SPINE + 0.6),
        (CHIN_TAB, Z_CHIN + 0.6),
        (TRIM_R, Z_TRIM + 0.6),
        (TRIM_L, Z_TRIM + 0.6),
    ]
    for idx, (poly, ztop) in enumerate(gun_cutters):
        cutter = prism(f"GunOuterCut_{idx}", poly, 3.5, ztop)
        bool_op(gun, cutter, "DIFFERENCE")
        bpy.data.objects.remove(cutter, do_unlink=True)

    # V 形嘴槽：只切入枪灰层，不到白坯顶面
    mouth_cut = prism("Mouth_V_Cutter", MOUTH_CHEVRON, Z_MOUTH_FLOOR, 6.2)
    bevel(mouth_cut, 0.05, segments=2, angle=0.5)
    bool_op(gun, mouth_cut, "DIFFERENCE")
    bpy.data.objects.remove(mouth_cut, do_unlink=True)

    gunmetal_parts = [gun]  # 已合并为一个连续枪灰对象

    # ---- 1 号银白件 = 原白坯 + 所有银白嵌层（嵌层伸入底座 0.04mm 融合）----
    silver_base = dup_obj(base_master, "Part_1_Silver_Base")
    for inlay in silver_inlays:
        bool_op(silver_base, inlay, "UNION")

    # 把黄眼两件合并为一个分件对象（两个互不接触闭合壳同属一个耗材）
    yellow_combined = dup_obj(eye_r, "Part_3_Yellow_Eyes_Temp")
    bool_op(yellow_combined, eye_l, "UNION")
    yellow_combined.name = "Part_3_Yellow_Eyes"
    # 将另外两件的引用更新为导出对象
    gun.name = "Part_2_Gunmetal_Helmet"

    formal_parts = [silver_base, gun, yellow_combined]
    return base_master, silver_base, gun, yellow_combined, formal_parts


def verify_stl_file(path):
    data = Path(path).read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    if count == 0:
        return 0, 1, (0, 0, 0), (0, 0, 0)
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    arr = np.frombuffer(data, dtype=dt, count=count, offset=84)["v"].reshape(-1, 3)
    verts, inv = np.unique(np.round(arr, 5), axis=0, return_inverse=True)
    faces = inv.reshape(-1, 3)
    ec, ed = Counter(), Counter()
    for a, b, c in faces:
        if a == b or b == c or c == a:
            continue
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            ec[(min(u, v), max(u, v))] += 1
            ed[(u, v)] += 1
    bad = sum(1 for e, cnt in ec.items() if cnt != 2 or ed[e] != 1 or ed[(e[1], e[0])] != 1)
    lo = tuple(round(float(v), 3) for v in verts.min(0))
    hi = tuple(round(float(v), 3) for v in verts.max(0))
    return count, bad, lo, hi


def export_formal_and_cuts(silver_base, gun, yellow):
    files = [
        (silver_base, "黑暗初代光之巨人_1号银白.stl"),
        (gun, "黑暗初代光之巨人_2号枪灰.stl"),
        (yellow, "黑暗初代光之巨人_3号暖黄.stl"),
    ]
    for obj, fn in files:
        export_stl(obj, fn)
        nf, bad, lo, hi = verify_stl_file(STL_DIR / fn)
        print(f"FORMAL {fn}: faces={nf}, bad_edges={bad}, bbox={lo}->{hi}", flush=True)
        if bad or nf == 0:
            raise RuntimeError(f"正式 STL 流形检查失败: {fn}, bad={bad}")

    # 单色一体直接由外形包络叠加（实体间有体积重叠）再挖镜片浅台与嘴槽，避免色块共面拼接
    single = import_blank()
    single.name = "Single_Envelope"
    env_adds = [
        (HELMET_POLY, 3.80, Z_G_BASE, 0.10),
        (CHEEK_R, Z_G_BASE - 0.18, Z_G_CHEEK, 0.08),
        (CHEEK_L, Z_G_BASE - 0.18, Z_G_CHEEK, 0.08),
        (SPINE, 3.80, Z_SPINE, 0.07),
        (EYE_R_OUT, 3.80, Z_BEZEL, 0.06),
        (EYE_L_OUT, 3.80, Z_BEZEL, 0.06),
        (CHIN_TAB, 3.80, Z_CHIN, 0.07),
        (TRIM_R, 3.80, Z_TRIM, 0.05),
        (TRIM_L, 3.80, Z_TRIM, 0.05),
    ]
    for idx, (poly, z0, z1, bw) in enumerate(env_adds):
        e = prism(f"EnvAdd_{idx}", poly, z0, z1)
        bevel(e, bw, segments=2)
        bool_op(single, e, "UNION")
        bpy.data.objects.remove(e, do_unlink=True)
    # 镜片顶面低于银框一圈，挖出 0.14mm 深的镜片浅台（与原彩色装配外形一致）
    for idx, poly in enumerate((EYE_R_IN, EYE_L_IN)):
        pocket = prism(f"LensPocket_{idx}", poly, Z_EYE, 6.8)
        bool_op(single, pocket, "DIFFERENCE")
        bpy.data.objects.remove(pocket, do_unlink=True)
    mcut = prism("SingleMouthCut", MOUTH_CHEVRON, Z_MOUTH_FLOOR, 6.8)
    bool_op(single, mcut, "DIFFERENCE")
    bpy.data.objects.remove(mcut, do_unlink=True)
    single.name = "dark_giant_single"
    export_stl(single, "黑暗初代光之巨人_单色一体.stl")
    nf, bad, lo, hi = verify_stl_file(STL_DIR / "黑暗初代光之巨人_单色一体.stl")
    print(f"FORMAL single: faces={nf}, bad_edges={bad}, bbox={lo}->{hi}", flush=True)
    if bad or nf == 0:
        raise RuntimeError(f"一体 STL 流形检查失败: bad={bad}")

    # 实体剖切预览件（x>=0 半侧）
    half_box = box("HalfBox", 0.0, 35.0, -30.0, 30.0, -10.0, 40.0)
    cut_jobs = [
        (single, "single.stl"),
        (silver_base, "c1.stl"),
        (gun, "c2.stl"),
        (yellow, "c3.stl"),
    ]
    for src, fn in cut_jobs:
        cut = dup_obj(src, "CutTemp")
        bool_op(cut, half_box, "INTERSECT")
        export_stl(cut, CUT_DIR / fn)
        nf_c, bad_c, _, _ = verify_stl_file(CUT_DIR / fn)
        print(f"CUT {fn}: faces={nf_c}, bad_edges={bad_c}", flush=True)
        if bad_c or nf_c == 0:
            raise RuntimeError(f"剖切预览 STL 异常: {fn}")
        bpy.data.objects.remove(cut, do_unlink=True)
    bpy.data.objects.remove(half_box, do_unlink=True)
    bpy.data.objects.remove(single, do_unlink=True)

    # 保存一个干净的分件工程（原始模型坐标，z 向上）
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_DIR / "黑暗初代光之巨人_分层模型.blend"))


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_exported_stls():
    # 清空场景，直接重新导入刚导出的 STL 渲染，确保所见即文件本身
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    items = [
        ("黑暗初代光之巨人_1号银白.stl", (0.78, 0.82, 0.88), 0.42, 0.3, None, 0.0),
        ("黑暗初代光之巨人_2号枪灰.stl", (0.10, 0.125, 0.16), 0.62, 0.3, None, 0.0),
        ("黑暗初代光之巨人_3号暖黄.stl", (1.0, 0.85, 0.38), 0.05, 0.24, (1.0, 0.76, 0.22), 0.4),
    ]
    colored = []
    for fn, col, met, rough, em, estr in items:
        bpy.ops.wm.stl_import(filepath=str(STL_DIR / fn))
        o = bpy.context.selected_objects[-1]
        mat = make_material("M_" + fn[:-4], col, met, rough, em, estr)
        o.data.materials.append(mat)
        o.rotation_euler.x = math.radians(90)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(32))
        o.select_set(False)
        colored.append(o)

    bpy.ops.wm.stl_import(filepath=str(STL_DIR / "黑暗初代光之巨人_单色一体.stl"))
    mono = bpy.context.selected_objects[-1]
    mono.data.materials.append(make_material("M_Mono", (0.66, 0.70, 0.76), 0.12, 0.42))
    mono.rotation_euler.x = math.radians(90)
    bpy.context.view_layer.objects.active = mono
    mono.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(32))
    mono.select_set(False)
    mono.hide_render = True

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1100
    scene.render.resolution_y = 1000
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.78, 0.82, 0.89, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55

    for name, loc, energy, size in [
        ("Key", (-48, -55, 72), 26000, 32),
        ("RimKey", (48, -25, 42), 18000, 26),
        ("Fill", (-30, -60, 25), 11000, 36),
        ("Back", (20, 65, 40), 24000, 38),
    ]:
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy, ld.size = energy, size
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc
        look_at(lo, (0, 0, 0))

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 68
    cam = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    views = [
        ("blender_relief_hero.png", (30, -92, 34)),
        ("blender_relief_front.png", (0, -100, 3)),
        ("blender_relief_side.png", (86, -42, 24)),
        ("blender_relief_back.png", (28, 92, 26)),
    ]
    for fn, pos in views:
        cam.location = pos
        look_at(cam, (0, 0, 0))
        scene.render.filepath = str(PREVIEW_DIR / fn)
        bpy.ops.render.render(write_still=True)

    for o in colored:
        o.hide_render = True
    mono.hide_render = False
    cam.location = (30, -92, 34)
    look_at(cam, (0, 0, 0))
    scene.render.filepath = str(PREVIEW_DIR / "blender_mono_hero.png")
    bpy.ops.render.render(write_still=True)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_DIR / "黑暗初代光之巨人_渲染预览.blend"))


def write_meta(peak):
    meta = {
        "title": "黑暗初代光之巨人 · 机械分层纯头部",
        "basePeakRise": round(float(peak), 3),
        "singleFile": "stl/黑暗初代光之巨人_单色一体.stl",
        "singleCutFile": "preview_cuts/single.stl",
        "parts": [
            {
                "id": "c1", "file": "stl/黑暗初代光之巨人_1号银白.stl", "cutFile": "preview_cuts/c1.stl",
                "name": "1 号 · 银白 PLA", "desc": "底座 + 中央直脊 / 眼眶框 / 下巴亮块",
                "color": "#cfd6e0", "metalness": 0.48, "roughness": 0.3,
            },
            {
                "id": "c2", "file": "stl/黑暗初代光之巨人_2号枪灰.stl", "cutFile": "preview_cuts/c2.stl",
                "name": "2 号 · 深钛枪灰", "desc": "主盔底片 + 下颌层阶甲片（嘴槽一体）",
                "color": "#2e3540", "metalness": 0.55, "roughness": 0.32,
            },
            {
                "id": "c3", "file": "stl/黑暗初代光之巨人_3号暖黄.stl", "cutFile": "preview_cuts/c3.stl",
                "name": "3 号 · 暖黄发光色", "desc": "双眼透镜嵌片",
                "color": "#ffdc62", "metalness": 0.05, "roughness": 0.26, "emissive": "#ffc928",
            },
        ],
        "presets": {
            "gunmetal": ["#cfd6e0", "#2e3540", "#ffdc62"],
            "silver": ["#cfd6e0", "#7c8798", "#ffdc62"],
        },
    }
    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

def main():
    bpy.context.preferences.filepaths.save_version = 0
    _, silver_base, gun, yellow, _ = build_layers()
    export_formal_and_cuts(silver_base, gun, yellow)

    # 读取实际最高层计算最大浮雕凸出
    data = (STL_DIR / "黑暗初代光之巨人_单色一体.stl").read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    v = np.frombuffer(data, dtype=dt, count=n, offset=84)["v"].reshape(-1, 3)
    peak = float(v[:, 2].max() - Z_FRONT)
    write_meta(peak)
    print(f"MECHA LAYER MODEL DONE, peak rise={peak:.3f} mm, max thickness={Z_FRONT + peak:.3f} mm", flush=True)

    render_exported_stls()
    print("MECHA RENDERS DONE", flush=True)


if __name__ == "__main__":
    main()
