# AniCharFridgin — 动漫人物冰箱贴白坯（OpenSCAD 参数化模型）

圆角正方形冰箱贴白坯，正面完整平整（用于 UV 打印 / 贴纸 / 滴胶动漫人物图案），背面正中一个圆形磁铁孔，适配 **Ø9.9 × 1.4 mm** 圆片磁铁（单颗居中）。孔型采用**自锁微锥孔**实现机械防掉，正常装配无需胶水。

## 成品规格

| 项目 | 数值 |
| --- | --- |
| 外形 | 39.5 × 39.5 mm 圆角正方形，圆角 R4.0 mm |
| 总厚度 | 3.9 mm |
| 适配磁铁 | 圆片磁铁 Ø9.9 × 1.4 mm × 1 颗 |
| 磁铁位置 | 背面正中（X/Y 居中），默认内凹约 0.25 mm |
| 锥面孔径 | 锥面 Ø10.18 → Ø9.83 mm（深 0.25 → 2.0 mm 处） |
| 孔口倒角 | 45° × 0.25 mm，背面倒角外缘直径 Ø10.68 mm |
| 孔总深 | 2.0 mm（自背面起算），正面剩余壁厚 1.9 mm |
| 排气 / 撬取缺口 | 孔边月牙形小槽，深 1.0 mm（默认方位角 0°，可调） |

## 预览图

背面（空孔）：![背面预览](previews/01_back.png)

背面（磁铁压入落座后，灰色为磁铁示意）：![背面带磁铁](previews/04_back_with_magnet.png)

正面（完整平整的图案面）：![正面预览](previews/02_front.png)

剖面尺寸标注（按“背面朝上”的打印方向绘制）：![剖面尺寸](previews/05_dimension_section.png)

## 防掉设计说明

- **自锁微锥孔楔紧**：孔内径随深度略缩小（每深入 1 mm 直径缩小 0.20 mm，半锥角约 5.7°，`tanθ ≈ 0.1`）。常见 PLA / PETG 与镀镍磁铁间的静摩擦系数 μ 约 0.2～0.3，满足自锁条件 `tanθ < μ`，压入后不会自行松脱。磁铁棱边楔在锥面上形成高接触压力，靠摩擦与机械咬合防掉。
- **对公差不敏感**：不同于直孔过盈配合“差 0.05 mm 要么压不进要么太松”，锥孔允许磁铁停在不同深度，磁铁直径偏大/偏小或孔略缩都能压紧。
- **保护磁铁与正面**：磁铁背面内凹约 0.25 mm，贴冰箱时由白坯底面接触冰箱表面，磁铁边缘不易磕碰崩边；孔底预留 0.35 mm 余量，落座由锥面楔紧决定，不会先顶到孔底。
- **可维护**：压装时缺口排气防止气阻；日后更换磁铁时，用薄刀片或镊子插入缺口撬起磁铁边缘即可取出。
- **为什么不用竖向弹臂卡扣**：在 3.9 mm 总厚度里，卡爪有效悬臂长度只有约 2 mm、长厚比过小，按 0.3 mm 倒扣量计算压入力很大、易掰断或压裂。自锁锥面在薄件上更可靠。

## 文件清单

| 文件 | 说明 |
| --- | --- |
| `fridge_magnet_blank.scad` | OpenSCAD 参数化源码（中文注释，含参数自检与控制台尺寸输出） |
| `fridge_magnet_blank.stl` | 正式白坯 STL（标准档 `fit_adjust = 0`） |
| `fit_test_A_tight.stl` | 配合试片 A 偏紧档（Ø20 mm 圆片，`fit_adjust = -0.05`，磁铁压至与背面基本齐平） |
| `fit_test_B_std.stl` | 配合试片 B 标准档（Ø20 mm 圆片，`fit_adjust = 0`，内凹约 0.25 mm） |
| `fit_test_C_loose.stl` | 配合试片 C 偏松档（Ø20 mm 圆片，`fit_adjust = +0.05`，内凹约 0.5 mm） |
| `previews/` | 预览与剖面示意图 PNG |
| `build_stl.ps1` | Windows PowerShell 一键导出正式 STL 与三档试片 STL 的脚本 |

## 打印建议

- **打印方向**：**正面贴热床、背面（磁铁孔开口）朝上**。锥孔越往上越宽、无内悬垂，全程**无需支撑、无桥接**，正面贴床也最平整。想要细腻图案面可用光面 PEI 或贴光面膜。
- **切片参数**：
  - 层高 0.2 mm（首层注意调平，避免象脚影响背面平整度——背面朝上打印时象脚对孔影响很小）；
  - 墙数（Wall loops / 周长）4～5 圈，填充 40%～60% 以上：孔周围环壁越接近实心，自锁夹持力越足；
  - 材料 PLA 或 PETG 均可（PETG 弹性略好、夹持感更好，但注意拉丝清理）。
- **试片验证**：不同机器、材料、孔径收缩差异较大，正式打印前建议先打三档 Ø20 mm 试片（体积小、几分钟一片），各压一颗磁铁选出最顺手的一档。

## 装配与拆卸

1. **压装**：把磁铁放在背面孔口对正（注意别吸歪），用平头钳夹住上下两面、或垫一块平木板在桌面上垂直压下。感到阻力明显上升、磁铁楔紧即可，**不必压到孔底**。
2. **磁极方向**：单颗磁铁没有方向冲突，直接压入即可；若想统一所有冰箱贴的磁极朝向（方便互吸或保持同样吸附力），压装前用一颗已标好极性的磁铁确认一下正反面。
3. **拆取**：从边缘小缺口插入薄刀片 / 镊子尖端，轻轻撬动磁铁边缘即可顶出。

## 参数调整（`fridge_magnet_blank.scad`）

在 OpenSCAD 中打开后直接修改顶部参数（或按 `F6` 渲染后用 `File → Export → Export as STL` 导出），也可命令行用 `-D 参数=值` 覆盖：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `size` | `39.5` | 正方形边长（mm） |
| `thickness` | `3.9` | 总厚度（mm） |
| `corner_r` | `4.0` | 圆角半径（mm） |
| `magnet_d` | `9.9` | 磁铁直径（mm） |
| `magnet_t` | `1.4` | 磁铁厚度（mm） |
| `taper` | `0.20` | 锥度：每深入 1 mm 孔径缩小量（mm）。设为 `0` 变为直孔（直孔过盈/间隙配合） |
| `recess` | `0.25` | 标准档磁铁压到位后背面内凹深度（mm） |
| `fit_adjust` | `0.0` | 孔径整体微调（mm）：**负数更紧**（磁铁落座更浅/更凸出），**正数更松**（压得更深）。建议每次以 ±0.03～0.05 步进调整 |
| `floor_gap` | `0.35` | 孔底相对理论落座位置的安全余量（防止先顶到孔底） |
| `chamfer` | `0.25` | 入口 45° 倒角尺寸（mm） |
| `pry_notch` | `true` | 是否保留排气 / 撬取缺口 |
| `notch_depth` | `1.0` | 缺口深度（mm） |
| `notch_rot` | `0` | 缺口方位角（度） |

辅助预览开关（不影响正常导出逻辑，按需使用）：
- `coupon = true`：只输出 Ø`coupon_d`（默认 20 mm）圆形试片；
- `show_magnet = true`：预览时画出银色磁铁，便于检查内凹落座效果；
- `cutaway = true`：沿过中心的剖面切掉一半做剖视检查；
- `view_flip = true`：把背面翻到上方显示，方便在 OpenSCAD GUI 里直接看背面孔。

## 一键重新导出 STL（Windows）

需要本机已安装 OpenSCAD（2021.01 及以上版本均可，脚本会自动查找 `C:\Program Files\OpenSCAD\` 或 PATH 中的 OpenSCAD）。

在 PowerShell 中运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_stl.ps1
```

如只想导出某几个特定参数版本，也可以直接用命令行（Windows 下建议用 `openscad.com` 以便看到控制台输出）：

```powershell
$osc = "C:\Program Files\OpenSCAD\openscad.com"
& $osc -o fridge_magnet_blank.stl fridge_magnet_blank.scad
& $osc -D "coupon=true" -D "fit_adjust=-0.05" -o fit_test_A_tight.stl fridge_magnet_blank.scad
& $osc -D "coupon=true" -D "fit_adjust=0"     -o fit_test_B_std.stl   fridge_magnet_blank.scad
& $osc -D "coupon=true" -D "fit_adjust=0.05"  -o fit_test_C_loose.stl fridge_magnet_blank.scad
```
