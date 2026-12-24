#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基于用户修改后的 Bambu Studio 工程生成「灰底板」4 色版本：
- 原用户 3MF 文件保持不动，输出到 黑暗初代光之巨人_灰底板.3mf
- 保留用户的 3 个摆盘实例位置、白/黑/黄 3 个料槽与 H2C PETG 设置
- 将原第 1 件拆成：白色嵌件（extruder=1）+ 独立灰色底板（extruder=4，新增第 4 料槽 #808080）
- 用 Bambu Studio CLI 真切片校验最终 G-code 包含 1,2,3,4 四个料槽，且 slice result.json 为 Success。
- 同步输出 4 个独立分件 STL 与 HTML 预览数据（model_meta.json）。
"""
from __future__ import annotations

import copy
import json
import shutil
import struct
import subprocess
import tempfile
import uuid
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC_3MF = HERE / "黑暗初代光之巨人.3mf"          # 用户在 00:26 修改过的 Bambu 工程
OUT_3MF = HERE / "黑暗初代光之巨人_灰底板.3mf"     # 新交付文件
STL_DIR = HERE / "stl"
CUT_DIR = HERE / "preview_cuts"
ORIG_BLANK_STL = ROOT / "fridge_magnet_blank.stl"

OPENSCAD = r"C:\Program Files\OpenSCAD\openscad.com"
BAMBU = r"C:\Program Files\Bambu Studio\bambu-studio.exe"

CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD_NS = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
BAMBU_NS = "http://schemas.bambulab.com/package/2021"
ET.register_namespace("", CORE_NS)
ET.register_namespace("p", PROD_NS)
ET.register_namespace("BambuStudio", BAMBU_NS)

GRAY_HEX = "#808080"
Z_FRONT = 3.9


# --------------------------- STL 读写与流形检查 ---------------------------

def write_binary_stl(path: Path, verts, tris):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"Dark Light Giant FDM STL".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            p0, p1, p2 = np.asarray(verts[a]), np.asarray(verts[b]), np.asarray(verts[c])
            n = np.cross(p1 - p0, p2 - p0)
            ln = np.linalg.norm(n)
            n = n / ln if ln > 1e-20 else np.zeros(3)
            f.write(struct.pack("<12fH", *(n.tolist() + list(p0) + list(p1) + list(p2)), 0))


def read_binary_stl_indexed(path: Path):
    data = Path(path).read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("attr", "<u2")])
    arr = np.frombuffer(data, dtype=dt, count=count, offset=84)["v"].reshape(-1, 3)
    verts, inv = np.unique(np.round(arr, 5), axis=0, return_inverse=True)
    raw_f = inv.reshape(-1, 3)
    faces = [tuple(map(int, t)) for t in raw_f if len(set(map(int, t))) == 3]
    ec, ed = Counter(), Counter()
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            ec[(min(u, v), max(u, v))] += 1
            ed[(u, v)] += 1
    bad = sum(1 for e, cnt in ec.items() if cnt != 2 or ed[e] != 1 or ed[(e[1], e[0])] != 1)
    assert bad == 0 and len(faces) > 0, f"非闭合流形网格 {path}: bad={bad}, faces={len(faces)}"
    return verts.tolist(), faces


# --------------------------- 几何拆分（用 OpenSCAD 切平面 z=3.9） ---------------------------

def prepare_meshes(tmp: Path):
    # 用 Blender 按同一组 2D 多边形直接构建“底面 z=3.9”的独立嵌件（只倒顶边，不与底座重叠）
    gen_path = (HERE / "build_dark_light_giant_layers.py").resolve()
    accent_out = (tmp / "accent_raw.stl").resolve()
    base_out = (tmp / "base_raw.stl").resolve()
    bscript = tmp / "build_parts.py"
    code = "\n".join([
        "import bpy, importlib.util",
        f"spec = importlib.util.spec_from_file_location('gen', r'{gen_path.as_posix()}')",
        "gen = importlib.util.module_from_spec(spec)",
        "spec.loader.exec_module(gen)",
        "gen.reset_scene()",
        "objs = []",
        "sp = gen.prism('Accent_Spine', gen.SPINE, gen.Z_FRONT, gen.Z_SPINE); gen.bevel(sp, 0.07, segments=2, angle=0.45); objs.append(sp)",
        "for name, po, pi in [('Accent_Bezel_R', gen.EYE_R_OUT, gen.EYE_R_IN), ('Accent_Bezel_L', gen.EYE_L_OUT, gen.EYE_L_IN)]:",
        "    b = gen.ring_prism(name, po, pi, gen.Z_FRONT, gen.Z_BEZEL); gen.bevel(b, 0.065, segments=2, angle=0.45); objs.append(b)",
        "ch = gen.prism('Accent_Chin', gen.CHIN_TAB, gen.Z_FRONT, gen.Z_CHIN); gen.bevel(ch, 0.08, segments=2, angle=0.45); objs.append(ch)",
        "for idx, po in enumerate((gen.TRIM_R, gen.TRIM_L)):",
        "    t = gen.prism(f'Accent_Trim_{idx}', po, gen.Z_FRONT, gen.Z_TRIM); gen.bevel(t, 0.05, segments=2, angle=0.45); objs.append(t)",
        "bpy.ops.object.select_all(action='DESELECT')",
        "for o in objs: o.select_set(True)",
        "bpy.context.view_layer.objects.active = objs[0]",
        f"bpy.ops.wm.stl_export(filepath=r'{accent_out.as_posix()}', export_selected_objects=True, ascii_format=False)",
        "base = gen.import_blank()",
        f"gen.export_stl(base, r'{base_out.as_posix()}')",
    ]) + "\n"
    bscript.write_text(code, encoding="utf-8")
    blender_exe = "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"
    subprocess.run([blender_exe, "-b", "--factory-startup", "-P", str(bscript)], cwd=str(tmp), check=True, timeout=120, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    av, at = read_binary_stl_indexed(accent_out)
    bv, bt = read_binary_stl_indexed(base_out)
    av_np = np.asarray(av)
    bv_np = np.asarray(bv)
    assert av_np[:, 2].min() >= Z_FRONT - 1e-4, f"嵌件最低 z 异常 {av_np[:,2].min()}"
    assert bv_np[:, 2].max() <= Z_FRONT + 1e-4 and abs(bv_np[:, 2].min()) < 1e-4, "底板 z 范围异常"
    print(f"拆分网格校验通过：白色嵌件 {len(at)} 面 (z>=3.9)，灰色底板 {len(bt)} 面 (z=0..3.9)", flush=True)
    return (av, at), (bv, bt)


# --------------------------- Bambu 3MF 修改 ---------------------------

def bbox_center(verts):
    a = np.asarray(verts)
    return (a.min(0) + a.max(0)) * 0.5


def fmt_transform(t):
    return "1 0 0 0 1 0 0 0 1 %.8f %.8f %.8f" % (t[0], t[1], t[2])


def fmt_matrix(t):
    # Bambu 4x4 矩阵（平移在第 4 列 index 3,7,11）
    vals = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    vals[3], vals[7], vals[11] = float(t[0]), float(t[1]), float(t[2])
    out = []
    for i, v in enumerate(vals):
        out.append(str(int(v)) if i not in (3, 7, 11) else "%.8f" % v)
    return " ".join(out)


def set_meta(el, key, value):
    for m in el.findall("metadata"):
        if m.attrib.get("key") == key:
            m.attrib["value"] = str(value)
            return
    ET.SubElement(el, "metadata", {"key": key, "value": str(value)})


def expand_project_config(cfg):
    new_cfg = {}
    for k, v in cfg.items():
        if not isinstance(v, list):
            new_cfg[k] = v
        elif k in ("filament_colour", "filament_multi_colour"):
            new_cfg[k] = v + [GRAY_HEX]
        elif k == "filament_self_index":
            new_cfg[k] = v + ["4"] * 3 if len(v) == 9 else v
        elif k == "filament_dev_value_count":
            out = []
            for s in v:
                ps = s.split(":")
                if len(ps) == 2 and "," in ps[1]:
                    nums = ps[1].split(",")
                    out.append(ps[0] + ":" + ",".join(nums + [nums[0]]))
                else:
                    out.append(s)
            new_cfg[k] = out
        elif len(v) == 3:
            new_cfg[k] = v + [v[0]]
        elif len(v) == 9:
            new_cfg[k] = v + v[0:3]
        elif len(v) == 12 and k.startswith("filament_dev_"):
            new_cfg[k] = v + v[0:4]
        elif len(v) == 24 and k.startswith("filament_dev_"):
            new_cfg[k] = v + v[0:8]
        elif k == "flush_volumes_matrix" and len(v) == 18:
            blocks = []
            for b in (v[0:9], v[9:18]):
                for i in range(4):
                    for j in range(4):
                        blocks.append("0" if i == j else (b[i * 3 + j] if i < 3 and j < 3 else b[1]))
            new_cfg[k] = blocks
        else:
            new_cfg[k] = v
    return new_cfg


def build_raw_3mf(tmp: Path, accent_mesh, base_mesh) -> Path:
    av, at = accent_mesh
    bv, bt = base_mesh
    c_white = bbox_center(av)
    c_base = bbox_center(bv)

    with zipfile.ZipFile(SRC_3MF) as z:
        names = z.namelist()
        contents = {n: z.read(n) for n in names}

    # 1) 3D/Objects/object_1.model：替换 id=1 为白嵌件局部网格，新增 id=4 灰底板局部网格
    obj_xml = ET.fromstring(contents["3D/Objects/object_1.model"])
    resources = obj_xml.find(f"{{{CORE_NS}}}resources")
    mesh1_el = resources.find(f"{{{CORE_NS}}}object[@id='1']/{{{CORE_NS}}}mesh")
    verts_el = mesh1_el.find(f"{{{CORE_NS}}}vertices")
    tris_el = mesh1_el.find(f"{{{CORE_NS}}}triangles")
    for ch in list(verts_el):
        verts_el.remove(ch)
    for ch in list(tris_el):
        tris_el.remove(ch)
    for x, y, z in np.asarray(av) - c_white:
        ET.SubElement(verts_el, f"{{{CORE_NS}}}vertex", {"x": f"{x:.5f}", "y": f"{y:.5f}", "z": f"{z:.5f}"})
    for a, b, c in at:
        ET.SubElement(tris_el, f"{{{CORE_NS}}}triangle", {"v1": str(a), "v2": str(b), "v3": str(c)})

    # 先移除旧 id=4（若存在）再添加灰底板 mesh
    for old in list(resources.findall(f"{{{CORE_NS}}}object[@id='4']")):
        resources.remove(old)
    base_obj = ET.Element(f"{{{CORE_NS}}}object", {"id": "4", "type": "model"})
    bmesh = ET.SubElement(base_obj, f"{{{CORE_NS}}}mesh")
    bverts = ET.SubElement(bmesh, f"{{{CORE_NS}}}vertices")
    for x, y, z in np.asarray(bv) - c_base:
        ET.SubElement(bverts, f"{{{CORE_NS}}}vertex", {"x": f"{x:.5f}", "y": f"{y:.5f}", "z": f"{z:.5f}"})
    btris = ET.SubElement(bmesh, f"{{{CORE_NS}}}triangles")
    for a, b, c in bt:
        ET.SubElement(btris, f"{{{CORE_NS}}}triangle", {"v1": str(a), "v2": str(b), "v3": str(c)})
    resources.append(base_obj)
    contents["3D/Objects/object_1.model"] = ET.tostring(obj_xml, encoding="utf-8", xml_declaration=True)

    # 2) 根 3dmodel.model：3 个装配父对象（id 4/5/6）均更新组件 1 平移并加入组件 4
    root_xml = ET.fromstring(contents["3D/3dmodel.model"])
    for meta in root_xml.findall(f"{{{CORE_NS}}}metadata"):
        if meta.attrib.get("name") == "Title":
            meta.text = "黑暗初代光之巨人"
    for parent in root_xml.findall(f"{{{CORE_NS}}}resources/{{{CORE_NS}}}object"):
        comps = parent.find(f"{{{CORE_NS}}}components")
        if comps is None:
            continue
        for comp in comps.findall(f"{{{CORE_NS}}}component"):
            if comp.attrib.get("objectid") == "1":
                comp.attrib["transform"] = fmt_transform(c_white)
        for old in list(comps.findall(f"{{{CORE_NS}}}component[@objectid='4']")):
            comps.remove(old)
        ET.SubElement(comps, f"{{{CORE_NS}}}component", {
            f"{{{PROD_NS}}}path": "/3D/Objects/object_1.model",
            "objectid": "4",
            f"{{{PROD_NS}}}UUID": str(uuid.uuid4()),
            "transform": fmt_transform(c_base),
        })
    contents["3D/3dmodel.model"] = ET.tostring(root_xml, encoding="utf-8", xml_declaration=True)

    # 3) model_settings.config：部件矩阵/挤出机/part 4/assemble 映射同步
    ms = ET.fromstring(contents["Metadata/model_settings.config"])
    out_name = OUT_3MF.name
    for o in ms.findall("object"):
        oid = o.attrib.get("id")
        if oid not in ("4", "5", "6"):
            continue
        parts = o.findall("part")
        p1 = next(p for p in parts if p.attrib.get("id") == "1")
        set_meta(p1, "name", "银白嵌件")
        set_meta(p1, "matrix", fmt_matrix(c_white))
        set_meta(p1, "source_file", out_name)
        set_meta(p1, "source_offset_x", "%.8f" % c_white[0])
        set_meta(p1, "source_offset_y", "%.8f" % c_white[1])
        set_meta(p1, "source_offset_z", "%.8f" % c_white[2])
        set_meta(p1, "extruder", "1")
        p1.find("mesh_stat").attrib["face_count"] = str(len(at))

        p4 = copy.deepcopy(p1)
        p4.attrib["id"] = "4"
        p4.attrib["uuid"] = str(uuid.uuid4())
        set_meta(p4, "name", "灰色底板")
        set_meta(p4, "matrix", fmt_matrix(c_base))
        set_meta(p4, "source_volume_id", "3")
        set_meta(p4, "source_offset_x", "%.8f" % c_base[0])
        set_meta(p4, "source_offset_y", "%.8f" % c_base[1])
        set_meta(p4, "source_offset_z", "%.8f" % c_base[2])
        set_meta(p4, "extruder", "4")
        p4.find("mesh_stat").attrib["face_count"] = str(len(bt))
        for pp in (p for p in o.findall("part") if p.attrib.get("id") in ("2", "3")):
            set_meta(pp, "source_file", out_name)
        for old in list(o.findall("part[@id='4']")):
            o.remove(old)
        o.append(p4)

        total_faces = sum(int(p.find("mesh_stat").attrib["face_count"]) for p in o.findall("part"))
        for m in o.findall("metadata"):
            if "face_count" in m.attrib and m.attrib.get("key") != "face_count":
                m.attrib["face_count"] = str(total_faces)
            if m.attrib.get("key") == "face_count":
                m.attrib["value"] = str(total_faces)

    plate = ms.find("plate")
    for m in plate.findall("metadata"):
        if m.attrib.get("key") in ("filament_maps", "filament_volume_maps"):
            toks = m.attrib["value"].split()
            m.attrib["value"] = " ".join(toks + [toks[0]])

    asm = ms.find("assemble")
    if asm is not None:
        items_old = list(asm.findall("assemble_item"))
        new_items = []
        v0_transforms = {}
        for it in items_old:
            vid = it.attrib.get("volume_id")
            oid = it.attrib.get("object_id")
            if vid == "0" and oid in ("4", "5", "6"):
                it.attrib["transform"] = fmt_transform(c_white)
                v0_transforms[oid] = it
        for it in items_old:
            asm.remove(it)
            asm.append(it)
        for oid in ("4", "5", "6"):
            if oid in v0_transforms:
                it4 = copy.deepcopy(v0_transforms[oid])
                it4.attrib["volume_id"] = "3"
                it4.attrib["transform"] = fmt_transform(c_base)
                asm.append(it4)
    contents["Metadata/model_settings.config"] = ET.tostring(ms, encoding="utf-8", xml_declaration=True)

    cfg = json.loads(contents["Metadata/project_settings.config"].decode("utf-8"))
    contents["Metadata/project_settings.config"] = json.dumps(expand_project_config(cfg), ensure_ascii=False).encode("utf-8")

    raw_path = tmp / "raw_4color.3mf"
    with zipfile.ZipFile(raw_path, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, contents[n])
    return raw_path


def run_bambu_roundtrip_and_slice(raw_path: Path, tmp: Path):
    bambu_out = tmp / "bambu_native.3mf"
    subprocess.run([BAMBU, "--export-3mf", str(bambu_out), str(raw_path)], cwd=str(tmp), check=True, timeout=120)
    assert bambu_out.exists() and bambu_out.stat().st_size > 50000

    candidates = [("Bambu 原生重存版", bambu_out), ("直接封装版", raw_path)]
    for label, path in candidates:
        sdir = tmp / ("slice_" + ("native" if "原生" in label else "raw"))
        sdir.mkdir(exist_ok=True)
        proc = subprocess.Popen([BAMBU, "--slice", "0", "--outputdir", str(sdir), str(path)], cwd=str(tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        so, se = proc.communicate(timeout=180)
        rj_file = sdir / "result.json"
        rc = -1
        err = ""
        if rj_file.exists():
            rj = json.loads(rj_file.read_text(encoding="utf-8"))
            rc = rj.get("return_code")
            err = rj.get("error_string", "")
        g_file = sdir / "plate_1.gcode"
        used_filaments = ""
        usage_line = ""
        if g_file.exists():
            header = g_file.read_text(encoding="utf-8", errors="replace")[:6000]
            for line in header.splitlines():
                if line.startswith("; filament:"):
                    used_filaments = line.split(":", 1)[1].strip()
                if line.startswith("; total filament length"):
                    usage_line = line
        print(f"[{label}] slice rc={rc}, error={err}, 使用料槽={used_filaments}, 用量={usage_line}", flush=True)
        ok_slots = set(used_filaments.split(",")) == {"1", "2", "3", "4"} if used_filaments else False
        if proc.returncode == 0 and rc == 0 and err == "Success." and ok_slots:
            return label, path

    raise RuntimeError("两种封装均未通过 Bambu 四料切片验证")


def verify_final_structure(path: Path):
    with zipfile.ZipFile(path) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config").decode("utf-8"))
        ms = ET.fromstring(z.read("Metadata/model_settings.config"))
        root_xml = ET.fromstring(z.read("3D/3dmodel.model"))
    assert cfg["filament_colour"] == ["#FFFFFF", "#000000", "#FCE300", GRAY_HEX], cfg["filament_colour"]
    ns = {"c": CORE_NS}
    builds = [i.attrib["transform"] for i in root_xml.findall("c:build/c:item", ns)]
    # 验证用户的 3 个摆盘位置保留
    expected_xy = [("135.41325", "180.74999"), ("135.41325", "139.25003"), ("93.91329", "160")]
    got_xy = [(t.split()[9], t.split()[10]) for t in builds]
    assert len(builds) == 3, f"build item 数量不是 3：{builds}"
    for ex, gy in zip(expected_xy, got_xy):
        assert abs(float(ex[0]) - float(gy[0])) < 1e-2 and abs(float(ex[1]) - float(gy[1])) < 1e-2, f"摆盘位置改变 {got_xy}"

    for o in ms.findall("object"):
        extrs = sorted(int(m.attrib["value"]) for p in o.findall("part") for m in p.findall("metadata") if m.attrib.get("key") == "extruder")
        assert extrs == [1, 2, 3, 4], f"对象 {o.attrib.get('id')} 部件挤出机异常 {extrs}"
    print("最终结构核验通过：3 个摆盘位置保留，每个模型含 [1,2,3,4] 四个料槽部件，配色 =", cfg["filament_colour"], flush=True)


# --------------------------- 同步 4 个 STL 与 HTML 元数据 ---------------------------

def sync_stls_and_meta(tmp: Path, accent_mesh, base_mesh):
    bv, bt = base_mesh
    av, at = accent_mesh
    base_stl_out = STL_DIR / "黑暗初代光之巨人_灰色底板.stl"
    accent_stl_out = STL_DIR / "黑暗初代光之巨人_白色嵌件.stl"
    write_binary_stl(base_stl_out, bv, bt)
    write_binary_stl(accent_stl_out, av, at)

    # 剖切预览件（复制到 ASCII 临时目录处理）
    sources = [base_stl_out, accent_stl_out, STL_DIR / "黑暗初代光之巨人_2号枪灰.stl", STL_DIR / "黑暗初代光之巨人_3号暖黄.stl"]
    for i, src in enumerate(sources, 1):
        sname = f"part{i}.stl"
        shutil.copy2(src, tmp / sname)
        (tmp / f"cut{i}.scad").write_text(
            f'intersection() {{ import("{sname}"); translate([0,-30,-10]) cube([40,60,40]); }}\n', encoding="ascii")
        out_tmp = tmp / f"cut{i}.stl"
        subprocess.run([OPENSCAD, "--export-format=binstl", "-o", str(out_tmp), str(tmp / f"cut{i}.scad")], cwd=str(tmp), check=True, timeout=60)
        _, faces = read_binary_stl_indexed(out_tmp)
        assert len(faces) > 0
        shutil.copy2(out_tmp, CUT_DIR / f"c{i}.stl")

    meta = {
        "title": "黑暗初代光之巨人 · 灰底板",
        "basePeakRise": 1.48,
        "singleFile": "stl/黑暗初代光之巨人_单色一体.stl",
        "singleCutFile": "preview_cuts/single.stl",
        "parts": [
            {
                "id": "c1", "file": "stl/黑暗初代光之巨人_灰色底板.stl", "cutFile": "preview_cuts/c1.stl",
                "name": "底板 · 灰色 PLA", "desc": "39.5mm 圆角底板（含自锁磁铁孔）",
                "color": "#808080", "metalness": 0.15, "roughness": 0.45,
            },
            {
                "id": "c2", "file": "stl/黑暗初代光之巨人_白色嵌件.stl", "cutFile": "preview_cuts/c2.stl",
                "name": "嵌件 · 银白 PLA", "desc": "中央脊条 / 眼眶框 / 翼耳银线 / 下巴亮块",
                "color": "#f4f6fa", "metalness": 0.42, "roughness": 0.3,
            },
            {
                "id": "c3", "file": "stl/黑暗初代光之巨人_2号枪灰.stl", "cutFile": "preview_cuts/c3.stl",
                "name": "主盔 · 黑色 PLA", "desc": "主盔层片与 V 嘴槽（沿用你的黑色料槽）",
                "color": "#20242b", "metalness": 0.45, "roughness": 0.33,
            },
            {
                "id": "c4", "file": "stl/黑暗初代光之巨人_3号暖黄.stl", "cutFile": "preview_cuts/c4.stl",
                "name": "双眼 · 暖黄 PLA", "desc": "双眼透镜嵌片",
                "color": "#FCE300", "metalness": 0.05, "roughness": 0.26, "emissive": "#FCE300",
            },
        ],
        "presets": {
            "gunmetal": ["#808080", "#f4f6fa", "#20242b", "#FCE300"],
            "silver": ["#808080", "#cfd6e0", "#606a78", "#FCE300"],
        },
    }
    meta_path = ROOT / "preview_app" / "model_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # 页面 3MF 下载链接指向新文件，说明文字更新为 4 料槽
    idx_path = ROOT / "preview_app" / "index.html"
    it = idx_path.read_text(encoding="utf-8")
    import re
    it = it.replace("/models/黑暗初代光之巨人.3mf", "/models/黑暗初代光之巨人_灰底板.3mf")
    it = it.replace("下载 黑暗初代光之巨人.3mf", "下载 灰底板版 3MF")
    it = re.sub(r"<h2>黑暗初代光之巨人 · 最终文件</h2>\s*<p class=\"note\">.*?</p>",
                "<h2>黑暗初代光之巨人 · 灰底板 3MF</h2><p class=\"note\">基于你在 Bambu Studio 修改后的工程重做：保留 3 个摆盘位置与白/黑/黄料色，底板拆为独立灰色料槽（共 4 料，Bambu 真切片验证通过）。</p>",
                it, flags=re.S)
    idx_path.write_text(it, encoding="utf-8")
    print("4 个分件 STL、preview_cuts 与 HTML 元数据已同步", flush=True)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="gray_base_work_"))
    try:
        accent_mesh, base_mesh = prepare_meshes(tmp)
        raw_path = build_raw_3mf(tmp, accent_mesh, base_mesh)
        label, chosen = run_bambu_roundtrip_and_slice(raw_path, tmp)
        verify_final_structure(chosen)
        shutil.copy2(chosen, OUT_3MF)
        print(f"已输出 {label}: {OUT_3MF} ({OUT_3MF.stat().st_size} B)", flush=True)
        sync_stls_and_meta(tmp, accent_mesh, base_mesh)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
