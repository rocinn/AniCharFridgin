# -*- coding: utf-8 -*-
"""用 Blender MANIFOLD 布尔生成 5 个剖切预览 STL（避免 OpenSCAD 对称面 CGAL 断言）。"""
from pathlib import Path
import bpy

HERE = Path(__file__).resolve().parent
STL_DIR = HERE / "stl"
CUT_DIR = HERE / "preview_cuts"

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.context.preferences.filepaths.save_version = 0

jobs = [
    ("黑暗初代光之巨人_还原版_1灰色底板.stl", "c1.stl"),
    ("黑暗初代光之巨人_还原版_2银白嵌件.stl", "c2.stl"),
    ("黑暗初代光之巨人_还原版_3黑色主壳.stl", "c3.stl"),
    ("黑暗初代光之巨人_还原版_4暖黄双眼.stl", "c4.stl"),
    ("黑暗初代光之巨人_还原版_单色一体.stl", "single.stl"),
]

# 切盒保留 x >= -0.137，避开 x=0 对称顶点
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(19.863, 0, 10))
box = bpy.context.active_object
box.scale = (40.0, 60.0, 40.0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

for fn, out_name in jobs:
    bpy.ops.wm.stl_import(filepath=str(STL_DIR / fn))
    obj = bpy.context.selected_objects[-1]
    mod = obj.modifiers.new("CutHalf", "BOOLEAN")
    mod.operation = "INTERSECT"
    mod.solver = "MANIFOLD"
    mod.object = box
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.stl_export(filepath=str(CUT_DIR / out_name), export_selected_objects=True, ascii_format=False)
    bpy.data.objects.remove(obj, do_unlink=True)
    print("CUT OK", out_name)
