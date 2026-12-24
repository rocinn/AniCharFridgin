#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将还原版的 4 个独立分件 STL 封装为 Bambu 原生 4 料 3MF，并做原生重存 + 真切片验证。"""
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
# 以用户在 Bambu Studio 里修改过的工程作为 H2C 机器/材料/摆盘模板（不改动该文件本身）
TEMPLATE_3MF = ROOT / "黑暗初代光之巨人" / "黑暗初代光之巨人.3mf"
OUT_3MF = HERE / "黑暗初代光之巨人_还原版.3mf"

BAMBU = r"C:\Program Files\Bambu Studio\bambu-studio.exe"
CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD_NS = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
BAMBU_NS = "http://schemas.bambulab.com/package/2021"
ET.register_namespace("", CORE_NS)
ET.register_namespace("p", PROD_NS)
ET.register_namespace("BambuStudio", BAMBU_NS)

# 逻辑料槽与用户的工程保持一致：1 白、2 黑、3 黄、4 灰底板
PART_SPECS = [
    ("1", "银白中脊下巴", HERE / "stl" / "黑暗初代光之巨人_还原版_2银白嵌件.stl", "1", "#FFFFFF"),
    ("2", "黑色曲面主壳", HERE / "stl" / "黑暗初代光之巨人_还原版_3黑色主壳.stl", "2", "#000000"),
    ("3", "暖黄双眼", HERE / "stl" / "黑暗初代光之巨人_还原版_4暖黄双眼.stl", "3", "#FCE300"),
    ("4", "灰色底板", HERE / "stl" / "黑暗初代光之巨人_还原版_1灰色底板.stl", "4", "#808080"),
]


def read_stl(path: Path):
    data = Path(path).read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    arr = np.frombuffer(data, dtype=dt, count=n, offset=84)["v"].reshape(-1, 3)
    verts, inv = np.unique(np.round(arr, 5), axis=0, return_inverse=True)
    faces = [tuple(map(int, t)) for t in inv.reshape(-1, 3) if len(set(map(int, t))) == 3]
    ec = Counter()
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            ec[(min(u, v), max(u, v))] += 1
    bad = sum(1 for cnt in ec.values() if cnt != 2)
    assert bad == 0 and len(faces) > 0, f"{path.name} 非闭合流形 bad={bad}"
    arr_v = np.asarray(verts)
    lo, hi = arr_v.min(0), arr_v.max(0)
    center = (lo + hi) * 0.5
    return arr_v.tolist(), faces, center.tolist(), (lo, hi)


def bbox_center(verts):
    a = np.asarray(verts)
    return ((a.min(0) + a.max(0)) * 0.5).tolist()


def fmt_transform(t):
    return "1 0 0 0 1 0 0 0 1 %.8f %.8f %.8f" % (t[0], t[1], t[2])


def fmt_matrix(t):
    vals = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    vals[3], vals[7], vals[11] = float(t[0]), float(t[1]), float(t[2])
    return " ".join(str(int(v)) if i not in (3, 7, 11) else "%.8f" % v for i, v in enumerate(vals))


def set_meta(el, key, value):
    for m in el.findall("metadata"):
        if m.attrib.get("key") == key:
            m.attrib["value"] = str(value)
            return
    ET.SubElement(el, "metadata", {"key": key, "value": str(value)})


def expand_project_config(cfg):
    out = {}
    for k, v in cfg.items():
        if not isinstance(v, list):
            out[k] = v
        elif k in ("filament_colour", "filament_multi_colour"):
            out[k] = v + ["#808080"]
        elif k == "filament_self_index":
            out[k] = v + ["4"] * 3 if len(v) == 9 else v
        elif k == "filament_dev_value_count":
            res = []
            for s in v:
                ps = s.split(":")
                if len(ps) == 2 and "," in ps[1]:
                    nums = ps[1].split(",")
                    res.append(ps[0] + ":" + ",".join(nums + [nums[0]]))
                else:
                    res.append(s)
            out[k] = res
        elif len(v) == 3:
            out[k] = v + [v[0]]
        elif len(v) == 9:
            out[k] = v + v[0:3]
        elif len(v) == 12 and k.startswith("filament_dev_"):
            out[k] = v + v[0:4]
        elif len(v) == 24 and k.startswith("filament_dev_"):
            out[k] = v + v[0:8]
        elif k == "flush_volumes_matrix" and len(v) == 18:
            blocks = []
            for b in (v[0:9], v[9:18]):
                for i in range(4):
                    for j in range(4):
                        blocks.append("0" if i == j else (b[i * 3 + j] if i < 3 and j < 3 else b[1]))
            out[k] = blocks
        else:
            out[k] = v
    return out


def build_raw(tmp: Path):
    with zipfile.ZipFile(TEMPLATE_3MF) as z:
        names = z.namelist()
        contents = {n: z.read(n) for n in names}

    assert b"BambuStudio" in contents["3D/3dmodel.model"], "模板不是用户 Bambu 工程"

    mesh_data = [read_stl(spec[2]) for spec in PART_SPECS]
    centers = [m[2] for m in mesh_data]

    # 1) object_1.model：放 4 个独立部件网格（局部坐标按各自 bbox 中心归零）
    obj_xml = ET.fromstring(contents["3D/Objects/object_1.model"])
    resources = obj_xml.find(f"{{{CORE_NS}}}resources")
    for ch in list(resources):
        resources.remove(ch)
    for idx, (spec, (verts, faces, center, _)) in enumerate(zip(PART_SPECS, mesh_data)):
        oid = spec[0]
        obj_el = ET.SubElement(resources, f"{{{CORE_NS}}}object", {"id": oid, "type": "model"})
        mesh_el = ET.SubElement(obj_el, f"{{{CORE_NS}}}mesh")
        verts_el = ET.SubElement(mesh_el, f"{{{CORE_NS}}}vertices")
        for x, y, z in np.asarray(verts) - np.asarray(center):
            ET.SubElement(verts_el, f"{{{CORE_NS}}}vertex", {"x": f"{x:.5f}", "y": f"{y:.5f}", "z": f"{z:.5f}"})
        tris_el = ET.SubElement(mesh_el, f"{{{CORE_NS}}}triangles")
        for a, b, c in faces:
            ET.SubElement(tris_el, f"{{{CORE_NS}}}triangle", {"v1": str(a), "v2": str(b), "v3": str(c)})
    contents["3D/Objects/object_1.model"] = ET.tostring(obj_xml, encoding="utf-8", xml_declaration=True)

    # 2) 根 3dmodel.model：3 个装配父对象统一引用 4 个分件部件
    root_xml = ET.fromstring(contents["3D/3dmodel.model"])
    for meta in root_xml.findall(f"{{{CORE_NS}}}metadata"):
        if meta.attrib.get("name") == "Title":
            meta.text = "黑暗初代光之巨人"
    for parent in root_xml.findall(f"{{{CORE_NS}}}resources/{{{CORE_NS}}}object"):
        comps = parent.find(f"{{{CORE_NS}}}components")
        if comps is None:
            continue
        for ch in list(comps):
            comps.remove(ch)
        for spec, center in zip(PART_SPECS, centers):
            oid = spec[0]
            ET.SubElement(comps, f"{{{CORE_NS}}}component", {
                f"{{{PROD_NS}}}path": "/3D/Objects/object_1.model",
                "objectid": oid,
                f"{{{PROD_NS}}}UUID": str(uuid.uuid4()),
                "transform": fmt_transform(center),
            })
    contents["3D/3dmodel.model"] = ET.tostring(root_xml, encoding="utf-8", xml_declaration=True)

    # 3) model_settings.config：每个对象 4 个 part，extruder 分别为 1,2,3,4
    ms = ET.fromstring(contents["Metadata/model_settings.config"])
    out_name = OUT_3MF.name
    for o in ms.findall("object"):
        if o.attrib.get("id") not in ("4", "5", "6"):
            continue
        old_parts = {p.attrib.get("id"): p for p in o.findall("part")}
        for p in list(o.findall("part")):
            o.remove(p)
        for idx, (spec, (_, faces, center, _)) in enumerate(zip(PART_SPECS, mesh_data)):
            oid, pname, _, extr, _ = spec
            tmpl = old_parts.get(oid) or old_parts.get("1") or next(iter(old_parts.values()))
            p = copy.deepcopy(tmpl)
            p.attrib["id"] = oid
            p.attrib["uuid"] = str(uuid.uuid4())
            set_meta(p, "name", pname)
            set_meta(p, "matrix", fmt_matrix(center))
            set_meta(p, "source_file", out_name)
            set_meta(p, "source_object_id", "0")
            set_meta(p, "source_volume_id", str(idx))
            set_meta(p, "source_offset_x", "%.8f" % center[0])
            set_meta(p, "source_offset_y", "%.8f" % center[1])
            set_meta(p, "source_offset_z", "%.8f" % center[2])
            set_meta(p, "extruder", extr)
            ms_el = p.find("mesh_stat")
            if ms_el is not None:
                ms_el.attrib["face_count"] = str(len(faces))
            o.append(p)
        total_faces = sum(len(m[1]) for m in mesh_data)
        for m in o.findall("metadata"):
            if "face_count" in m.attrib and m.attrib.get("key") != "face_count":
                m.attrib["face_count"] = str(total_faces)
            if m.attrib.get("key") == "face_count":
                m.attrib["value"] = str(total_faces)

    for m in ms.find("plate").findall("metadata"):
        if m.attrib.get("key") in ("filament_maps", "filament_volume_maps"):
            toks = m.attrib["value"].split()
            m.attrib["value"] = " ".join(toks + [toks[0]])

    asm = ms.find("assemble")
    if asm is not None:
        # 保留 instance 项，重建 volume 项（4 个分件矩阵）
        inst_items = [it for it in list(asm) if it.attrib.get("instance_id") is not None]
        for ch in list(asm):
            asm.remove(ch)
        for it in inst_items:
            asm.append(it)
        for parent_oid in ("4", "5", "6"):
            for idx, center in enumerate(centers):
                ET.SubElement(asm, "assemble_item", {
                    "object_id": parent_oid,
                    "volume_id": str(idx),
                    "transform": fmt_transform(center),
                })
    contents["Metadata/model_settings.config"] = ET.tostring(ms, encoding="utf-8", xml_declaration=True)

    cfg = json.loads(contents["Metadata/project_settings.config"].decode("utf-8"))
    contents["Metadata/project_settings.config"] = json.dumps(expand_project_config(cfg), ensure_ascii=False).encode("utf-8")

    raw = tmp / "raw.3mf"
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, contents[n])
    return raw


def verify_and_slice(raw: Path, tmp: Path):
    native = tmp / "native.3mf"
    subprocess.run([BAMBU, "--export-3mf", str(native), str(raw)], cwd=str(tmp), check=True, timeout=120)
    assert native.exists()

    for label, candidate in (("native", native), ("raw", raw)):
        sdir = tmp / f"slice_{label}"
        sdir.mkdir(exist_ok=True)
        p = subprocess.Popen([BAMBU, "--slice", "0", "--outputdir", str(sdir), str(candidate)], cwd=str(tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p.communicate(timeout=180)
        rj_p = sdir / "result.json"
        rc, err = -1, ""
        if rj_p.exists():
            rj = json.loads(rj_p.read_text(encoding="utf-8"))
            rc, err = rj.get("return_code"), rj.get("error_string")
        used = ""
        g = sdir / "plate_1.gcode"
        if g.exists():
            for line in g.read_text(encoding="utf-8", errors="replace")[:6000].splitlines():
                if line.startswith("; filament:"):
                    used = line.split(":", 1)[1].strip()
                if line.startswith("; total filament length"):
                    print(f"[{label}] {line}", flush=True)
        print(f"[{label}] slice rc={rc} error={err} filaments={used}", flush=True)
        if p.returncode == 0 and rc == 0 and err == "Success." and set(used.split(",")) == {"1", "2", "3", "4"}:
            return candidate
    raise RuntimeError("Bambu 切片验收未通过")


def final_check(path: Path):
    with zipfile.ZipFile(path) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config").decode("utf-8"))
        ms = ET.fromstring(z.read("Metadata/model_settings.config"))
        root_xml = ET.fromstring(z.read("3D/3dmodel.model"))
    assert cfg["filament_colour"] == ["#FFFFFF", "#000000", "#FCE300", "#808080"], cfg["filament_colour"]
    ns = {"c": CORE_NS}
    builds = [i.attrib["transform"].split()[9:11] for i in root_xml.findall("c:build/c:item", ns)]
    assert len(builds) == 3, builds
    for o in ms.findall("object"):
        extrs = sorted(int(m.attrib["value"]) for p in o.findall("part") for m in p.findall("metadata") if m.attrib.get("key") == "extruder")
        assert extrs == [1, 2, 3, 4], extrs
    print("最终 3MF 结构核验通过：", builds, cfg["filament_colour"], flush=True)


def sync_meta():
    s_stl = HERE / "stl" / "黑暗初代光之巨人_还原版_单色一体.stl"
    data = s_stl.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    v = np.frombuffer(data, dtype=dt, count=n, offset=84)["v"].reshape(-1, 3)
    peak = float(v[:, 2].max() - 3.9)
    meta = {
        "title": "黑暗初代光之巨人 · 还原版",
        "basePeakRise": round(peak, 3),
        "singleFile": "stl/黑暗初代光之巨人_还原版_单色一体.stl",
        "singleCutFile": "preview_cuts/single.stl",
        "parts": [
            {
                "id": "c1", "file": "stl/黑暗初代光之巨人_还原版_1灰色底板.stl", "cutFile": "preview_cuts/c1.stl",
                "name": "底板 · 灰色", "desc": "独立灰色底板（4 号料槽，含自锁磁铁孔）",
                "color": "#808080", "metalness": 0.05, "roughness": 0.45,
            },
            {
                "id": "c2", "file": "stl/黑暗初代光之巨人_还原版_2银白嵌件.stl", "cutFile": "preview_cuts/c2.stl",
                "name": "中脊与下巴 · 银白", "desc": "直贯银色中脊与下巴亮块（1 号料槽）",
                "color": "#F4F6FA", "metalness": 0.65, "roughness": 0.25,
            },
            {
                "id": "c3", "file": "stl/黑暗初代光之巨人_还原版_3黑色主壳.stl", "cutFile": "preview_cuts/c3.stl",
                "name": "主壳与嘴窝 · 黑色", "desc": "高光深黑曲面主壳与 V 嘴窝（2 号料槽）",
                "color": "#171B22", "metalness": 0.75, "roughness": 0.24,
            },
            {
                "id": "c4", "file": "stl/黑暗初代光之巨人_还原版_4暖黄双眼.stl", "cutFile": "preview_cuts/c4.stl",
                "name": "双眼 · 暖黄", "desc": "饱满杏仁暖黄眼（3 号料槽 #FCE300）",
                "color": "#FCE300", "metalness": 0.04, "roughness": 0.3, "emissive": "#FCE300",
            },
        ],
        "presets": {
            "gunmetal": ["#808080", "#F4F6FA", "#171B22", "#FCE300"],
            "silver": ["#808080", "#E2E8F0", "#2A303B", "#FCE300"],
        },
    }
    (ROOT / "preview_app" / "model_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    srv = ROOT / "preview_app" / "server.mjs"
    st = srv.read_text(encoding="utf-8")
    import re
    st = re.sub(r"const modelRoot = path\.join\(workspace, '[^']+'\);",
                "const modelRoot = path.join(workspace, '黑暗初代光之巨人_还原版');", st)
    srv.write_text(st, encoding="utf-8")

    idx = ROOT / "preview_app" / "index.html"
    it = idx.read_text(encoding="utf-8")
    it = it.replace("黑暗初代光之巨人 · 机械分层", "黑暗初代光之巨人 · 还原版")
    it = re.sub(r"<h1>黑暗初代光之巨人[^<]*</h1>", "<h1>黑暗初代光之巨人 · 还原版</h1>", it)
    it = re.sub(r"<p class=\"subtitle\">.*?</p>", "<p class=\"subtitle\">Blender 曲面浮雕还原版（非机械风）；含底板共 4 色，保留原白坯与自锁磁铁孔</p>", it, flags=re.S)
    it = it.replace('href="/models/黑暗初代光之巨人_灰底板.3mf"', 'href="/models/黑暗初代光之巨人_还原版.3mf"')
    it = it.replace("下载 灰底板版 3MF", "下载 还原版 3MF")
    it = re.sub(r"<h2>黑暗初代光之巨人[^<]*3MF</h2><p class=\"note\">.*?</p>",
                "<h2>黑暗初代光之巨人 · 还原版 3MF</h2><p class=\"note\">Bambu 原生 4 料工程：1 白嵌件、2 黑主壳、3 暖黄眼、4 灰底板；已通过 Bambu 真切片验证，保留你排好的 3 个摆盘位置。</p>",
                it, flags=re.S)
    it = re.sub(r"<p class=\"note\">共 4 个料槽：.*?</p>",
                "<p class=\"note\">含底板共 4 色：灰底板（4 号槽）+ 银白中脊下巴（1 号槽）+ 黑色主壳（2 号槽）+ 暖黄双眼（3 号槽）。</p>",
                it, flags=re.S)
    idx.write_text(it, encoding="utf-8")

    vp = ROOT / "preview_app" / "verify_and_capture.mjs"
    vt = vp.read_text(encoding="utf-8").replace("path.resolve('黑暗初代光之巨人/previews')", "path.resolve('黑暗初代光之巨人_还原版/previews')")
    vp.write_text(vt, encoding="utf-8")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="sculpt_pkg_"))
    try:
        raw = build_raw(tmp)
        chosen = verify_and_slice(raw, tmp)
        final_check(chosen)
        shutil.copy2(chosen, OUT_3MF)
        print(f"还原版 3MF 输出完成: {OUT_3MF} ({OUT_3MF.stat().st_size} B)", flush=True)
        sync_meta()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
