#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑暗初代光之巨人 · 还原版（非机械风，连续光滑曲面浮雕）
- 按参考图比例构建光滑有机高度场 H(x,y)：深黑高光主壳 + 直贯银色中脊 + 饱满杏仁眼 + 弧形翼耳 + V 嘴窝 + 下巴亮块
- 4 色（含底板共 4 种）：
  1 灰底板 (#808080, z=0..3.9 原白坯与磁铁孔)
  2 银白嵌件 (#FFFFFF, z>=3.9: 中脊/眼框/下巴亮块)
  3 深黑主壳 (#000000, z>=3.9: 其余曲面浮雕与 V 嘴窝)
  4 暖黄双眼 (#FCE300, z>=3.9: 透镜)
- 非底座 3 件由同一张连续 cap 用精确互补矢量掩膜切出，零重叠、顶面共享连续曲面。
"""
from __future__ import annotations

import math
import shutil
import struct
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MplPath
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import Delaunay, cKDTree
from scipy.ndimage import gaussian_filter, gaussian_filter1d, distance_transform_edt
from scipy.interpolate import RegularGridInterpolator
from scipy.interpolate import RegularGridInterpolator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STL_DIR = HERE / "stl"
CUT_DIR = HERE / "preview_cuts"
GEN_DIR = HERE / "generated"
OPENSCAD = r"C:\Program Files\OpenSCAD\openscad.com"
ORIG_BLANK = ROOT / "fridge_magnet_blank.stl"
FRONT_Z = 3.9

PX0, PY0 = 236.0, 308.0
SX, SY = 0.0685, 0.0578


def bezier(p0, p1, p2, p3, n=30):
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    p0, p1, p2, p3 = [np.asarray(p, dtype=float) for p in (p0, p1, p2, p3)]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t**2 * p2 + t**3 * p3


def to_mm(px):
    p = np.asarray(px, dtype=float)
    return np.column_stack([(p[:, 0] - PX0) * SX, (PY0 - p[:, 1]) * SY])


def ensure_ccw(poly):
    p = np.asarray(poly, dtype=float)
    area = 0.5 * sum(p[i, 0] * p[(i + 1) % len(p), 1] - p[(i + 1) % len(p), 0] * p[i, 1] for i in range(len(p)))
    return p[::-1].copy() if area < 0 else p


def poly_area(poly):
    p = np.asarray(poly)
    return 0.5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


def mirror_px(poly):
    p = np.asarray(poly, dtype=float).copy()
    p[:, 0] = 2 * PX0 - p[:, 0]
    return p


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sample_polyline(poly, step=0.1, closed=True):
    p = np.asarray(poly, dtype=float)
    q = np.vstack([p, p[:1]]) if closed else p
    out = []
    for a, b in zip(q[:-1], q[1:]):
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        for i in range(n):
            out.append(a + (b - a) * (i / n))
    return np.asarray(out)


def poly_sdf(points, poly):
    """有符号距离，正数在内部。points Nx2。"""
    pts = np.asarray(points, dtype=float)
    p = np.asarray(poly, dtype=float)
    a = p
    b = np.roll(p, -1, axis=0)
    ab = b - a
    pa = pts[:, None, :] - a[None, :, :]
    t = np.clip(np.sum(pa * ab[None, :, :], axis=2) / np.maximum(np.sum(ab * ab, axis=1), 1e-12), 0, 1)
    proj = a[None, :, :] + t[:, :, None] * ab[None, :, :]
    d = np.sqrt(np.min(np.sum((pts[:, None, :] - proj) ** 2, axis=2), axis=1))
    inside = MplPath(ensure_ccw(p)).contains_points(pts, radius=1e-7)
    return np.where(inside, d, -d)


# --------------------------- 参考比例几何轮廓 ---------------------------

# 单一光滑外轮廓：顶部细刃 -> 圆弧头冠 -> 弧形侧翼耳 -> 圆润下颌尖 -> 底弧（左右镜像）
fin_right = np.vstack([
    bezier((236, 17), (238, 17), (241, 18), (242, 22), 6),
    bezier((242, 22), (242, 48), (242, 70), (242, 86), 16),
])
dome_right = bezier((242, 84), (274, 78), (336, 152), (351, 230), 34)
wing1_right = bezier((351, 230), (375, 240), (406, 264), (423, 282), 18)
wing2_right = bezier((423, 282), (420, 300), (416, 312), (413, 326), 12)
wing3_right = bezier((413, 326), (407, 360), (402, 392), (396, 416), 18)
wing4_right = bezier((396, 416), (386, 422), (376, 432), (368, 446), 12)
jaw_right = bezier((360, 452), (342, 512), (300, 570), (266, 604), 30)
bot_right = bezier((266, 604), (254, 601), (244, 597), (236, 595), 12)
# 外轮廓去掉硬折角，改为翼耳到下颌连续平滑过渡
wing_to_cheek_right = bezier((413, 326), (405, 374), (380, 422), (360, 452), 26)
right_all = np.vstack([fin_right, dome_right, wing1_right, wing2_right, wing_to_cheek_right, jaw_right, bot_right])
left_up = mirror_px(right_all[-2:0:-1])
raw_dom = ensure_ccw(to_mm(np.vstack([right_all, left_up])))
# 等弧长重采样后周期高斯柔化，使翼尖/下颌尖圆润有机、无星形硬角
def resample_closed(poly, step):
    pts = np.vstack([poly, poly[:1]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    L = cum[-1]
    t = np.linspace(0, L, int(math.ceil(L / step)), endpoint=False)
    out = np.column_stack([np.interp(t, cum, pts[:, 0]), np.interp(t, cum, pts[:, 1])])
    return out
dom_rs = resample_closed(raw_dom, 0.11)
dom_rs[:, 0] = gaussian_filter1d(dom_rs[:, 0], 1.2, mode='wrap')
dom_rs[:, 1] = gaussian_filter1d(dom_rs[:, 1], 1.2, mode='wrap')
DOMAIN_POLY = ensure_ccw(dom_rs)

# 饱满杏仁眼（参考图大眼轮廓）
EYE_R_OUT_PX = np.array([
    *bezier((260, 392), (268, 345), (312, 308), (360, 309), 40),
    *bezier((360, 309), (371, 322), (356, 392), (318, 425), 32),
    *bezier((318, 425), (296, 433), (273, 417), (260, 392), 30),
])
EYE_R_OUT_PX = np.array([311.0, 369.0]) + 1.07 * (EYE_R_OUT_PX - np.array([311.0, 369.0]))
EYE_L_OUT_PX = mirror_px(EYE_R_OUT_PX)
C_R = np.array([311.0, 369.0])
C_L = np.array([2 * PX0 - C_R[0], C_R[1]])

EYE_R_IN_PX = EYE_R_OUT_PX.copy()
EYE_L_IN_PX = EYE_L_OUT_PX.copy()

EYE_R_OUT = ensure_ccw(to_mm(EYE_R_OUT_PX))
EYE_L_OUT = ensure_ccw(to_mm(EYE_L_OUT_PX))
EYE_R_IN = ensure_ccw(to_mm(EYE_R_IN_PX))
EYE_L_IN = ensure_ccw(to_mm(EYE_L_IN_PX))

# 直贯中央银色中脊（下端到嘴槽上方，上端延伸到细刃）
SPINE_POLY = ensure_ccw(to_mm(np.array([
    (230.4, 22), (241.6, 22), (241.6, 492), (239.5, 508), (236.0, 513), (232.5, 508), (230.4, 492)
], dtype=float)))


def bezier_e(p0, p1, p2, p3, n=20):
    t = np.linspace(0, 1, n, endpoint=True)[:, None]
    p0, p1, p2, p3 = [np.asarray(p, dtype=float) for p in (p0, p1, p2, p3)]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t**2 * p2 + t**3 * p3


def closed_from(segs):
    arr = np.vstack([segs[0]] + [s[1:] for s in segs[1:]])
    if np.linalg.norm(arr[0] - arr[-1]) < 1e-6:
        arr = arr[:-1]
    return arr


# 1. 细月牙弧形银白唇脊：两端收尖，中段厚约 0.45mm，圆润弧线（非宽银片）
_lip_top = bezier_e((164, 518), (206, 546), (266, 547), (308, 515), 56)
_lip_bot = bezier_e((308, 515), (266, 559), (206, 558), (164, 518), 56)
UPPER_LIP = ensure_ccw(to_mm(closed_from([_lip_top, _lip_bot])))

# 2. 深黑梯形嘴腔（纯黑壳内部凹槽，仅用于塑造 H，不作为白色边界，避免细碎色块）
DARK_POCKET = ensure_ccw(to_mm(np.array([
    (198, 543.5), (274, 543.0), (270, 548.5), (260, 559.0), (212, 559.0), (202, 548.5)
], dtype=float)))

# 3. 下巴银白圆角凸台（紧凑梯形，不与唇腔或底谷粘连）
c_chin_top = bezier_e((253, 561.0), (245, 560.5), (227, 560.8), (219, 561.5), 14)
c_chin_l = bezier_e((219, 561.5), (219.6, 569), (220.5, 576), (222, 582), 10)
c_chin_b = bezier_e((222, 582), (230, 583.0), (242, 582.8), (250, 582), 12)
c_chin_r = bezier_e((250, 582), (251, 575), (252.3, 567), (253, 561.0), 10)
CHIN_TAB = ensure_ccw(to_mm(closed_from([c_chin_top, c_chin_l, c_chin_b, c_chin_r])))

# 4. 下巴下方黑壳内 V 谷（仅塑造 H，属于黑色主壳）
BOTTOM_VALLEY = ensure_ccw(to_mm(np.array([
    (222, 584.5), (250, 584.0), (244, 591), (236, 594), (228, 591)
], dtype=float)))


def compute_rise(pts):
    """正面 z=3.9 以上的连续光滑浮雕高度（mm）。"""
    x, y = pts[:, 0], pts[:, 1]
    ax = np.abs(x)
    u = x / 10.2
    v = (y - 1.2) / 15.0
    dome = np.exp(-0.62 * (u * u + v * v))
    cheek = np.exp(-((ax - 5.6) / 3.4) ** 2 - ((y + 4.5) / 5.5) ** 2)
    r = 0.28 + 1.38 * dome ** 0.8 + 0.20 * cheek

    # 眉弓柔弧：沿眼上弧上方 0.95mm 的平滑凸起
    brow_curve_r = EYE_R_OUT[:40] + np.array([0.0, 0.85])
    brow_curve_l = EYE_L_OUT[:40] + np.array([0.0, 0.85])
    def dist_line(p, line):
        a, b = line[:-1], line[1:]
        ab = b - a
        pa = p[:, None, :] - a[None, :, :]
        t = np.clip(np.sum(pa * ab[None, :, :], axis=2) / np.maximum(np.sum(ab * ab, axis=1), 1e-12), 0, 1)
        proj = a[None, :, :] + t[:, :, None] * ab[None, :, :]
        return np.sqrt(np.min(np.sum((p[:, None, :] - proj) ** 2, axis=2), axis=1))
    d_brow = np.minimum(dist_line(pts, brow_curve_r), dist_line(pts, brow_curve_l))
    r += 0.24 * np.exp(-(d_brow / 0.85) ** 2)
    # 两侧下颌内斜棱甲片（从嘴侧斜向两片下颌尖）
    jl = np.array([[d, v] for d, v in [(-3.9, -13.0), (-2.7, -14.8), (-1.6, -17.1)]])
    # 直接用 mm 坐标定义左右内斜棱线，统一转 mm 后计算距离
    jaw_line_l = to_mm(np.array([(174, 532), (190, 568), (206, 598)], dtype=float))
    jaw_line_r = to_mm(np.array([(298, 532), (282, 568), (266, 598)], dtype=float))
    def d_polyline(p, line):
        a, b = line[:-1], line[1:]
        ab = b - a
        pa = p[:, None, :] - a[None, :, :]
        t = np.clip(np.sum(pa * ab[None, :, :], axis=2) / np.maximum(np.sum(ab * ab, axis=1), 1e-12), 0, 1)
        proj = a[None, :, :] + t[:, :, None] * ab[None, :, :]
        return np.sqrt(np.min(np.sum((p[:, None, :] - proj) ** 2, axis=2), axis=1))
    d_jaw = np.minimum(d_polyline(pts, jaw_line_l), d_polyline(pts, jaw_line_r))
    r += 0.30 * np.exp(-(d_jaw / 0.85) ** 2)

    # 面颊向嘴部柔和收束
    sd_dom = poly_sdf(pts, DOMAIN_POLY)
    r *= (0.14 + 0.86 * sstep(0.0, 2.8, sd_dom))

    # 深色眼窝微凸圈 + 暖黄饱满透镜弧面（黄眼直接贴黑面，无银框）
    sd_out = np.maximum(poly_sdf(pts, EYE_R_OUT), poly_sdf(pts, EYE_L_OUT))
    sd_in = np.maximum(poly_sdf(pts, EYE_R_IN), poly_sdf(pts, EYE_L_IN))
    # 眼眶外侧细暗棱让眼型更清晰
    rim_band = np.exp(-((sd_out + 0.32) / 0.42) ** 2) * (1 - sstep(-0.05, 0.15, sd_out))
    r += 0.12 * rim_band
    lens_w = sstep(-0.14, 0.14, sd_in)
    r_lens = 1.06 + 0.30 * sstep(0.0, 1.0, sd_in)
    r = r * (1 - lens_w) + r_lens * lens_w

    # 1) 细月牙银白唇脊：窄而高的圆润金属唇棱
    sd_lip = poly_sdf(pts, UPPER_LIP)
    lw = sstep(-0.12, 0.12, sd_lip)
    r_lip = 1.62 + 0.30 * sstep(0.0, 0.20, sd_lip)
    r = r * (1 - lw) + r_lip * lw

    # 2) 深黑梯形嘴腔凹槽（唇脊下方的黑开口）
    sd_p = poly_sdf(pts, DARK_POCKET)
    pw = sstep(-0.24, 0.22, sd_p)
    r = r * (1 - pw) + 0.24 * pw

    # 3) 下巴银白凸台
    sd_ch = poly_sdf(pts, CHIN_TAB)
    cw = sstep(-0.16, 0.16, sd_ch)
    r_ch = 1.18 + 0.12 * sstep(0.0, 0.35, sd_ch)
    r = r * (1 - cw) + r_ch * cw

    # 4) 下巴下方深 V 谷
    sd_v = poly_sdf(pts, BOTTOM_VALLEY)
    vw = sstep(-0.2, 0.2, sd_v)
    r = r * (1 - vw) + 0.24 * vw

    # 直贯中央银白中脊（宽度与顶部细刃一致，无台阶）
    sd_sp = poly_sdf(pts, SPINE_POLY)
    sw = sstep(-0.1, 0.14, sd_sp)
    r_sp = 1.86 + 0.04 * np.tanh((y + 2.0) / 12.0)
    r = r * (1 - sw) + r_sp * sw

    return np.maximum(r, 0.22)


# --------------------------- 三角化与闭合 cap ---------------------------

def build_triangulation(domain_poly):
    bpts = sample_polyline(domain_poly, step=0.11)
    path = MplPath(domain_poly)
    xs = np.arange(-14.0, 14.01, 0.175)
    ys = np.arange(-17.2, 17.21, 0.175)
    gx, gy = np.meshgrid(xs, ys)
    gp = np.column_stack([gx.ravel(), gy.ravel()])
    gp = gp[path.contains_points(gp)]
    d, _ = cKDTree(bpts).query(gp)
    gp = gp[d > 0.07]
    allp = np.unique(np.round(np.vstack([bpts, gp]), 5), axis=0)
    f = Delaunay(allp).simplices.copy()
    f = f[path.contains_points(allp[f].mean(axis=1))]
    v = allp[f]
    cross = (v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1]) - (v[:, 1, 1] - v[:, 0, 1]) * (v[:, 2, 0] - v[:, 0, 0])
    f = f[np.abs(cross) > 1e-4]
    cross = cross[np.abs(cross) > 1e-4]
    f[cross < 0] = f[cross < 0][:, [0, 2, 1]]
    return allp, f


def cap_triangles(p2d, r, faces, z_bottom):
    n = len(p2d)
    tris_id = [tuple(map(int, t)) for t in faces]
    tris_id += [(int(n + c), int(n + b), int(n + a)) for a, b, c in faces]
    uc, dm = Counter(), {}
    for a, b, c in faces:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            uc[(min(u, v), max(u, v))] += 1
            dm[(min(u, v), max(u, v))] = (u, v)
    for (u0, v0), cnt in uc.items():
        if cnt == 1:
            u, v = dm[(u0, v0)]
            tris_id.extend([(n + u, n + v, v), (n + u, v, u)])

    def pos(idx):
        i = idx % n
        z = z_bottom if idx >= n else FRONT_Z + float(r[i])
        return np.array([float(p2d[i, 0]), float(p2d[i, 1]), z])

    ec, ed = Counter(), Counter()
    tris = []
    for ia, ib, ic in tris_id:
        tris.append((pos(ia), pos(ib), pos(ic)))
        for u, w in ((ia, ib), (ib, ic), (ic, ia)):
            ec[(min(u, w), max(u, w))] += 1
            ed[(u, w)] += 1
    bad = sum(1 for e, cnt in ec.items() if cnt != 2 or ed[e] != 1 or ed[(e[1], e[0])] != 1)
    assert bad == 0, f"cap 非流形 {bad}"
    return np.asarray(tris, dtype=np.float32)


def write_binary_stl(path, tris):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"Dark Light Giant Sculpt FDM".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            n = np.cross(t[1] - t[0], t[2] - t[0])
            ln = np.linalg.norm(n)
            n = n / ln if ln > 1e-20 else np.zeros(3)
            f.write(struct.pack("<12fH", *(n.tolist() + t.ravel().tolist()), 0))


def verify_stl(path):
    data = Path(path).read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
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
    return count, bad, verts.min(0).tolist(), verts.max(0).tolist()


def fmt_pts(poly):
    return "[" + ", ".join(f"[{x:.4f}, {y:.4f}]" for x, y in poly) + "]"


def write_scad_files():
    masks_scad = f"""// 还原版矢量色区掩膜（自动生成，单位 mm）
module mask_yellow_2d() {{
    union() {{
        polygon(points={fmt_pts(EYE_R_IN)});
        polygon(points={fmt_pts(EYE_L_IN)});
    }}
}}

module mask_white_2d() {{
    union() {{
        polygon(points={fmt_pts(SPINE_POLY)});
        polygon(points={fmt_pts(UPPER_LIP)});
        polygon(points={fmt_pts(CHIN_TAB)});
    }}
}}

module mask_black_2d() {{
    difference() {{
        polygon(points={fmt_pts(DOMAIN_POLY)});
        union() {{
            mask_yellow_2d();
            mask_white_2d();
        }}
    }}
}}
"""
    (HERE / "sculpt_masks.scad").write_text(masks_scad, encoding="utf-8")

    # 非底座 cap 底在 z=3.86，切片时以 z=3.9 平面切出分件底面；single 则与底座重叠融合
    slicer_scad = """use <sculpt_masks.scad>
part_mode = "white";
mode_part = 0;
z_front = 3.9;
module cap() { import("generated/cap_full.stl", convexity=12); }
module slice_mask() {
    intersection() {
        cap();
        translate([0,0,z_front]) linear_extrude(height=20, convexity=12) children();
    }
}
module full_cap() {
    // 下探 0.04mm 到白坯内，供单色一体融合
    intersection() { cap(); translate([-30,-30,3.86]) cube([60,60,20]); }
}
if (part_mode == "white") slice_mask() mask_white_2d();
else if (part_mode == "black") slice_mask() mask_black_2d();
else if (part_mode == "yellow") slice_mask() mask_yellow_2d();
else if (part_mode == "base_bin") import("generated/base_bin.stl", convexity=12);
else if (part_mode == "single") union() { import("generated/base_bin.stl", convexity=12); full_cap(); }
else if (part_mode == "cut1") intersection() { slice_mask(); } // placeholder
"""
    # 切片 mask 子模块：直接写明确 3 个切片模块，避免 children 歧义
    slicer_scad = """use <sculpt_masks.scad>
part_mode = "white";
z_front = 3.9;
module cap() { import("generated/cap_full.stl", convexity=12); }
module w_part() { intersection() { cap(); translate([0,0,z_front]) linear_extrude(height=20, convexity=12) mask_white_2d(); } }
module b_part() { intersection() { cap(); translate([0,0,z_front]) linear_extrude(height=20, convexity=12) mask_black_2d(); } }
module y_part() { intersection() { cap(); translate([0,0,z_front]) linear_extrude(height=20, convexity=12) mask_yellow_2d(); } }
module single() { union() { import("generated/base_bin.stl", convexity=12); intersection() { cap(); translate([-30,-30,3.86]) cube([60,60,20]); } } }
if (part_mode == "white") w_part();
else if (part_mode == "black") b_part();
else if (part_mode == "yellow") y_part();
else if (part_mode == "base_bin") import("generated/base_bin.stl", convexity=12);
else if (part_mode == "single") single();
"""
    (HERE / "slice_sculpt.scad").write_text(slicer_scad, encoding="utf-8")


def main():
    for d in (STL_DIR, CUT_DIR, GEN_DIR):
        d.mkdir(parents=True, exist_ok=True)

    # 细规则网格 + 高斯平滑，消除多边形 SDF 分段折痕，获得丝滑金属面
    xs_g = np.arange(-14.0, 14.001, 0.09)
    ys_g = np.arange(-17.4, 17.401, 0.09)
    GX, GY = np.meshgrid(xs_g, ys_g)
    gxy = np.column_stack([GX.ravel(), GY.ravel()])
    R0 = compute_rise(gxy).reshape(GX.shape)
    dom_path = MplPath(DOMAIN_POLY)
    inside_g = dom_path.contains_points(gxy).reshape(GX.shape)
    _, nn_idx = distance_transform_edt(~inside_g, return_indices=True)
    Rfill = R0[tuple(nn_idx)]
    Rsmooth = gaussian_filter(Rfill, sigma=2.2)
    interp_h = RegularGridInterpolator((ys_g, xs_g), Rsmooth, bounds_error=False, fill_value=0.22)

    p2d, faces = build_triangulation(DOMAIN_POLY)
    r = np.maximum(interp_h(np.column_stack([p2d[:, 1], p2d[:, 0]])), 0.22)
    cap = cap_triangles(p2d, r, faces, z_bottom=3.8)
    write_binary_stl(GEN_DIR / "cap_full.stl", cap)
    write_scad_files()

    tmp = Path(tempfile.mkdtemp(prefix="sculpt_slice_"))
    try:
        shutil.copy2(GEN_DIR / "cap_full.stl", tmp / "cap_full.stl")
        shutil.copy2(ORIG_BLANK, tmp / "orig_blank.stl")
        (tmp / "masks.scad").write_text((HERE / "sculpt_masks.scad").read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "run.scad").write_text(
            (HERE / "slice_sculpt.scad").read_text(encoding="utf-8")
            .replace("use <sculpt_masks.scad>", "use <masks.scad>")
            .replace("generated/cap_full.stl", "cap_full.stl")
            .replace("generated/base_bin.stl", "base_bin.stl"),
            encoding="utf-8",
        )
        (tmp / "tobin.scad").write_text('import("orig_blank.stl");\n', encoding="ascii")
        subprocess.run([OPENSCAD, "--export-format=binstl", "-o", str(GEN_DIR / "base_bin.stl"), str(tmp / "tobin.scad")], cwd=str(tmp), check=True, timeout=60, stdout=subprocess.PIPE)
        shutil.copy2(GEN_DIR / "base_bin.stl", tmp / "base_bin.stl")

        jobs = [
            ("part_base.stl", "base_bin", STL_DIR / "黑暗初代光之巨人_还原版_1灰色底板.stl"),
            ("part_white.stl", "white", STL_DIR / "黑暗初代光之巨人_还原版_2银白嵌件.stl"),
            ("part_black.stl", "black", STL_DIR / "黑暗初代光之巨人_还原版_3黑色主壳.stl"),
            ("part_yellow.stl", "yellow", STL_DIR / "黑暗初代光之巨人_还原版_4暖黄双眼.stl"),
            ("part_single.stl", "single", STL_DIR / "黑暗初代光之巨人_还原版_单色一体.stl"),
        ]
        for tmp_name, mode, dst in jobs:
            subprocess.run([OPENSCAD, "--export-format=binstl", "-D", f'part_mode="{mode}"', "-o", str(tmp / tmp_name), str(tmp / "run.scad")], cwd=str(tmp), check=True, timeout=120, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            nf, bad, lo, hi = verify_stl(tmp / tmp_name)
            assert bad == 0 and nf > 0, f"{mode} 非流形 bad={bad}"
            shutil.copy2(tmp / tmp_name, dst)
            print(f"STL {dst.name}: faces={nf}, bad={bad}, z={lo[2]:.3f}..{hi[2]:.3f}", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    peak = float(r.max())
    print(f"浮雕峰值 {peak:.3f} mm（正面以上），最大总厚 {FRONT_Z + peak:.3f} mm；X 范围 [{p2d[:,0].min():.2f},{p2d[:,0].max():.2f}]", flush=True)


if __name__ == "__main__":
    main()
