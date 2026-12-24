# -*- coding: utf-8 -*-
"""在 Blender 中导入还原版导出的 STL，赋予 4 色金属材质并渲染预览与 .blend 工程。"""
import math
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
STL_DIR = HERE / "stl"
OUT_DIR = HERE / "previews"
BLEND_DIR = HERE / "blender"
OUT_DIR.mkdir(exist_ok=True)
BLEND_DIR.mkdir(exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.context.preferences.filepaths.save_version = 0

PARTS = [
    ("黑暗初代光之巨人_还原版_1灰色底板.stl", (0.34, 0.35, 0.38), 0.05, 0.45, None, 0.0),
    ("黑暗初代光之巨人_还原版_2银白嵌件.stl", (0.88, 0.90, 0.93), 0.78, 0.22, None, 0.0),
    ("黑暗初代光之巨人_还原版_3黑色主壳.stl", (0.020, 0.025, 0.034), 0.88, 0.22, None, 0.0),
    ("黑暗初代光之巨人_还原版_4暖黄双眼.stl", (0.95, 0.60, 0.03), 0.03, 0.36, (0.95, 0.58, 0.02), 0.16),
]


def make_mat(name, col, met, rough, em, es):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Metallic"].default_value = met
    b.inputs["Roughness"].default_value = rough
    if em is not None:
        b.inputs["Emission Color"].default_value = (*em, 1)
        b.inputs["Emission Strength"].default_value = es
    return mat


colored = []
for fn, col, met, rough, em, es in PARTS:
    bpy.ops.wm.stl_import(filepath=str(STL_DIR / fn))
    o = bpy.context.selected_objects[-1]
    o.name = fn[:-4]
    o.data.materials.append(make_mat("Mat_" + o.name, col, met, rough, em, es))
    o.rotation_euler.x = math.radians(90)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
    o.select_set(False)
    colored.append(o)

bpy.ops.wm.stl_import(filepath=str(STL_DIR / "黑暗初代光之巨人_还原版_单色一体.stl"))
mono = bpy.context.selected_objects[-1]
mono.data.materials.append(make_mat("Mat_Mono_PLA", (0.46, 0.49, 0.55), 0.12, 0.42, None, 0.0))
mono.rotation_euler.x = math.radians(90)
bpy.context.view_layer.objects.active = mono
mono.select_set(True)
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
mono.select_set(False)
mono.hide_render = True

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.render.resolution_x = 1000
scene.render.resolution_y = 1100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass

world = bpy.data.worlds.new("StudioWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]

lights = []
for name, loc, energy, sx, sy, color in [
    ("Key_L", (-48, -42, 48), 22000, 26, 45, (1.0, 0.96, 0.9)),
    ("Soft_R", (42, -30, 26), 24000, 30, 50, (0.88, 0.93, 1.0)),
    ("Top_Rim", (8, 10, 70), 15000, 36, 36, (0.92, 0.96, 1.0)),
    ("Fill_Front", (0, -70, 12), 11000, 50, 50, (1.0, 0.98, 0.94)),
]:
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(lo)
    lo.location = loc
    direction = Vector((0, 0, 1)) - lo.location
    lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    lights.append(lo)


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


cd = bpy.data.cameras.new("Cam")
cd.lens = 72
cam = bpy.data.objects.new("Cam", cd)
bpy.context.collection.objects.link(cam)
scene.camera = cam


def set_dark_bg(dark):
    if dark:
        bg.inputs["Color"].default_value = (0.018, 0.022, 0.032, 1)
        bg.inputs["Strength"].default_value = 0.35
    else:
        bg.inputs["Color"].default_value = (0.80, 0.84, 0.90, 1)
        bg.inputs["Strength"].default_value = 0.6


# 1. 深色背景正面还原对比（不露方板边角的特写构图）
set_dark_bg(True)
cd.lens = 92
cam.location = (3, -95, 2)
look_at(cam, (0, 0, 0.8))
scene.render.resolution_x = 900
scene.render.resolution_y = 1150
scene.render.filepath = str(OUT_DIR / "sculpt_ref_front_dark.png")
bpy.ops.render.render(write_still=True)
cd.lens = 72

# 2. 深色背景微侧 3/4 金属光泽图
cam.location = (32, -102, 20)
look_at(cam, (0, 0, 0.8))
scene.render.filepath = str(OUT_DIR / "sculpt_ref_angle_dark.png")
bpy.ops.render.render(write_still=True)

# 3. 浅色背景四色磁贴斜视
set_dark_bg(False)
scene.render.resolution_x = 1100
scene.render.resolution_y = 1000
cam.location = (34, -96, 38)
look_at(cam, (0, 0, 0))
scene.render.filepath = str(OUT_DIR / "sculpt_hero_light.png")
bpy.ops.render.render(write_still=True)

# 4. 浅色正面四色
cam.location = (0, -104, 3)
look_at(cam, (0, 0, 0.5))
scene.render.filepath = str(OUT_DIR / "sculpt_front_light.png")
bpy.ops.render.render(write_still=True)

# 4b. 嘴部正交特写（纯色背景，无地平线，便于直接对比嘴部结构）
set_dark_bg(True)
bg.inputs['Color'].default_value = (0.16, 0.18, 0.21, 1)
bg.inputs['Strength'].default_value = 1.0
scene.render.resolution_x = 1000
scene.render.resolution_y = 720
cd.type = 'ORTHO'
cd.ortho_scale = 15.5
cam.location = (0, -80, -13.2)
look_at(cam, (0, -3.5, -13.4))
scene.render.filepath = str(OUT_DIR / "sculpt_mouth_closeup.png")
bpy.ops.render.render(write_still=True)
cd.type = 'PERSP'
cd.lens = 72

# 5. 侧面浮雕厚度
cam.location = (90, -38, 24)
look_at(cam, (0, 0, 0))
scene.render.filepath = str(OUT_DIR / "sculpt_side_light.png")
bpy.ops.render.render(write_still=True)

# 6. 背面磁铁孔
cam.location = (28, 94, 26)
look_at(cam, (0, 0, 0))
scene.render.filepath = str(OUT_DIR / "sculpt_back_light.png")
bpy.ops.render.render(write_still=True)

# 7. 单色一体打印效果
for o in colored:
    o.hide_render = True
mono.hide_render = False
cam.location = (30, -96, 34)
look_at(cam, (0, 0, 0))
scene.render.filepath = str(OUT_DIR / "sculpt_mono_light.png")
bpy.ops.render.render(write_still=True)

bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_DIR / "黑暗初代光之巨人_还原版.blend"))
print("SCULPT RENDERS DONE", flush=True)
