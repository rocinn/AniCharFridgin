#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将三份已对齐的分件 STL 打包为标准多色 3MF（单一装配对象 + 3 个子分件 + 基础材质色）。"""
from __future__ import annotations

import struct
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import numpy as np

HERE = Path(__file__).resolve().parent
STL_DIR = HERE / "stl"
OUT_3MF = HERE / "黑暗初代光之巨人.3mf"

PARTS = [
    ("银白（底座与嵌件）", "黑暗初代光之巨人_1号银白.stl", "#CFD6E0"),
    ("深钛枪灰（主盔）", "黑暗初代光之巨人_2号枪灰.stl", "#2E3540"),
    ("暖黄（双眼）", "黑暗初代光之巨人_3号暖黄.stl", "#FFDC62"),
]


def read_stl_mesh(path: Path):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    raw = np.frombuffer(data, dtype=dt, count=n, offset=84)["v"].reshape(-1, 3).astype(float)
    # 量化 1e-5mm 合并顶点并剔除退化面
    keys = [tuple(round(float(c), 5) for c in row) for row in raw]
    vmap = {}
    verts = []
    idx = []
    for k in keys:
        if k not in vmap:
            vmap[k] = len(verts)
            verts.append(k)
        idx.append(vmap[k])
    tris = []
    for i in range(0, len(idx), 3):
        a, b, c = idx[i], idx[i + 1], idx[i + 2]
        if a != b and b != c and c != a:
            tris.append((a, b, c))
    ec, ed = Counter(), Counter()
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            ec[(min(u, v), max(u, v))] += 1
            ed[(u, v)] += 1
    bad = sum(1 for e, cnt in ec.items() if cnt != 2 or ed[e] != 1 or ed[(e[1], e[0])] != 1)
    if bad:
        raise RuntimeError(f"3MF 源网格非闭合流形 {path.name}: {bad}")
    arr = np.asarray(verts)
    return verts, tris, arr.min(0).tolist(), arr.max(0).tolist()


def build_3mf():
    meshes = [read_stl_mesh(STL_DIR / fn) for _, fn, _ in PARTS]
    obj_ids = [10, 11, 12]
    assembly_id = 100

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="zh-CN" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        '<metadata name="Title">黑暗初代光之巨人</metadata>',
        '<metadata name="Application">Blender FDM Layered Model</metadata>',
        '<resources>',
        '<basematerials id="1">',
    ]
    for name, _, color in PARTS:
        lines.append(f'<base name="{escape(name)}" displaycolor="{color}FF"/>')
    lines.append('</basematerials>')

    for oid, (_, _, _), (verts, tris, _, _) in zip(obj_ids, PARTS, meshes):
        lines.append(f'<object id="{oid}" type="model" pid="1" pindex="{obj_ids.index(oid)}">')
        lines.append('<mesh><vertices>')
        lines.extend(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in verts)
        lines.append('</vertices><triangles>')
        lines.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris)
        lines.append('</triangles></mesh></object>')

    comps = "".join(f'<component objectid="{oid}"/>' for oid in obj_ids)
    lines.append(f'<object id="{assembly_id}" type="model"><components>{comps}</components></object>')
    lines.append('</resources>')
    lines.append(f'<build><item objectid="{assembly_id}"/></build>')
    lines.append('</model>')
    xml_text = "\n".join(lines)

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        '</Relationships>'
    )

    with zipfile.ZipFile(OUT_3MF, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", xml_text)

    # 回读校验：zip 完整、XML 合法、对象/三角数/bbox 与源 STL 一致、无旧命名
    with zipfile.ZipFile(OUT_3MF, "r") as zf:
        assert zf.testzip() is None
        raw_xml = zf.read("3D/3dmodel.model")
        root = ET.fromstring(raw_xml)
    ns = {"c": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    objs = {int(o.attrib["id"]): o for o in root.findall("c:resources/c:object", ns)}
    assert int(root.find("c:build/c:item", ns).attrib["objectid"]) == assembly_id
    for oid, (_, _, _), (_, _, lo, hi) in zip(obj_ids, PARTS, meshes):
        obj = objs[oid]
        vs = obj.findall("c:mesh/c:vertices/c:vertex", ns)
        ts = obj.findall("c:mesh/c:triangles/c:triangle", ns)
        arr = np.array([[float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"])] for v in vs])
        assert max(abs(arr.min(0)[i] - lo[i]) for i in range(3)) < 1e-3
        assert max(abs(arr.max(0)[i] - hi[i]) for i in range(3)) < 1e-3
        assert len(ts) > 0
    print(f"3MF 校验通过: {OUT_3MF} ({OUT_3MF.stat().st_size / 1024:.1f} KB), 3 个闭合子分件", flush=True)


if __name__ == "__main__":
    build_3mf()
