// ============================================================================
// 动漫人物冰箱贴 · 白坯（圆角正方形 + 背面居中自锁锥孔，单磁铁防掉）
// 单位：mm    适用：OpenSCAD 2021.01+
// ----------------------------------------------------------------------------
// 结构说明：
//   1. 正面（z = thickness 面）为完整平整平面，用于 UV 打印 / 贴纸 / 滴胶图案。
//   2. 背面正中一个圆孔放磁铁，孔为微锥度自锁孔：上口略大、孔底略小。
//      磁铁压入时外圈楔紧在锥面上，半锥角约 5.7°（tanθ ≈ 0.1，小于 PLA 与镀镍磁铁
//      的摩擦系数，满足自锁），无需胶水即可防掉；对磁铁尺寸公差也不敏感。
//   3. 默认磁铁背面内凹约 0.25mm，保护磁铁边缘不磕碰，同时保持强磁吸附。
//   4. 孔边一个小缺口：压装时排气，日后要换磁铁时插刀片/镊子一撬即可取出。
//   5. 推荐打印方向：正面贴热床、背面朝上（模型当前方向翻转 180°，即默认朝向
//      在切片软件里选“背面朝上”），全程无悬空桥接、无需支撑；锥孔朝上打印时
//      孔壁越往上越宽，完全没有悬垂。
// ============================================================================

/* [外形尺寸] */
size        = 39.5;   // 正方形边长（宽/长）
thickness   = 3.9;    // 总厚度
corner_r    = 4.0;    // 圆角半径（按需调整）

/* [磁铁尺寸] */
magnet_d    = 9.9;    // 磁铁直径
magnet_t    = 1.4;    // 磁铁厚度

/* [磁铁配合 / 防掉] */
taper       = 0.20;   // 锥度：每深入 1mm 孔径缩小多少 mm。0 = 直孔（纯过盈/间隙配合）
recess      = 0.25;   // 标准档磁铁压到位后，磁铁背面距底面的内凹深度
fit_adjust  = 0.0;    // 孔径整体微调：负数更紧（磁铁更浅/更凸出），正数更松（压得更深）
floor_gap   = 0.35;   // 孔底与磁铁理论落座位置的安全余量（防止先顶到底）
chamfer     = 0.25;   // 孔口 45° 导入倒角，方便压装对位
pry_notch   = true;   // 是否保留边缘排气/撬取缺口
notch_depth = 1.0;    // 缺口深度（自背面起算）
notch_rot   = 0;      // 缺口所在方位角（度），0 = +X 方向

/* [预览与试片选项] */
coupon      = false;  // true 时只输出 Ø20mm 圆形试片（快速验证配合手感）
coupon_d    = 20.0;   // 试片直径
show_magnet = false;  // 预览时显示磁铁（银色）
cutaway     = false;  // 沿过中心与缺口的剖面切开一半（剖视检查用）
view_flip   = false;  // 预览辅助：把背面翻到上方方便观察（不影响导出默认 STL）

$fn = 96;

// ------------------------- 派生尺寸（勿随意改） -------------------------
d_lead       = recess + magnet_t;          // 标准档磁铁内侧棱压到位时的深度
pocket_depth = d_lead + floor_gap;         // 锥孔总深度（自背面起算）

// 深度 z 处的孔径
function dia_at(z) = magnet_d + taper * (d_lead - z) + fit_adjust;

// 预览用：磁铁外侧面（靠冰箱一面）所在深度
magnet_outer_depth = (taper == 0)
                   ? (pocket_depth - magnet_t)
                   : (d_lead + fit_adjust / taper - magnet_t);

// ------------------------- 参数自检 -------------------------
assert(size > 0 && thickness > 0, "尺寸必须为正数");
assert(corner_r > 0 && 2 * corner_r < size, "corner_r 圆角半径不合理");
assert(taper >= 0, "taper 锥度不能为负");
assert(recess >= 0, "recess 内凹量不能为负");
assert(pocket_depth > d_lead, "floor_gap 必须为正数");
assert(thickness - pocket_depth >= 1.2,
       "正面剩余壁厚不足 1.2mm，请减小 recess/floor_gap 或增大 thickness");
assert(dia_at(pocket_depth) > magnet_d * 0.85, "孔底直径过小，请检查参数");

echo(str("边长 ", size, " x ", size, "  厚度 ", thickness, "  圆角 R", corner_r));
echo(str("锥面上口直径(倒角下) = ", round(dia_at(chamfer) * 100) / 100,
         " mm，倒角外缘直径 = ", round((dia_at(chamfer) + 2 * chamfer) * 100) / 100,
         " mm，孔底直径 = ", round(dia_at(pocket_depth) * 100) / 100,
         " mm，孔深 = ", round(pocket_depth * 100) / 100, " mm"));
echo(str("锥半角 = ", round(atan(taper / 2) * 100) / 100,
         " 度，正面剩余厚度 = ", round((thickness - pocket_depth) * 100) / 100, " mm"));
if (taper > 0)
    echo(str("fit_adjust = ", fit_adjust, " 时，磁铁背面深度约 ",
             round(magnet_outer_depth * 100) / 100, " mm（负值=凸出背面）"));

// ------------------------- 建模 -------------------------

module rounded_prism() {
    linear_extrude(height = thickness)
        offset(r = corner_r)
            square([size - 2 * corner_r, size - 2 * corner_r], center = true);
}

// 环形扇片 2D（缺口用）
module ring_sector_2d(r_in, r_out, a) {
    n = 32;
    difference() {
        intersection() {
            circle(r = r_out);
            polygon(concat([[0, 0]],
                [for (i = [0 : n])
                    let (ang = -a / 2 + a * i / n)
                    [(r_out + 1) * cos(ang), (r_out + 1) * sin(ang)]]));
        }
        circle(r = r_in);
    }
}

module pocket_cone_cut() {
    // 从背面 z=-0.5（模型外）一直切到孔底 z=pocket_depth，保证线性锥面精确
    translate([0, 0, -0.5])
        cylinder(h  = pocket_depth + 0.5,
                 r1 = dia_at(-0.5) / 2,
                 r2 = dia_at(pocket_depth) / 2);
}

module pocket_chamfer_cut() {
    // 45° 入口倒角：过点 (z=chamfer, r=dia_at(chamfer)/2)，斜率 1
    r_top = dia_at(chamfer) / 2;
    translate([0, 0, -0.5])
        cylinder(h  = chamfer + 0.5,
                 r1 = r_top + chamfer + 0.5,
                 r2 = r_top);
}

module pry_notch_cut() {
    // 尽量不侵入磁铁空间，同时保证缺口底部与孔壁相交连通
    r_in = min(magnet_d / 2 + 0.03, dia_at(notch_depth) / 2 - 0.05);
    translate([0, 0, -0.5])
        linear_extrude(height = notch_depth + 0.5, convexity = 4)
            rotate([0, 0, notch_rot])
                ring_sector_2d(r_in, magnet_d / 2 + 2.0, 30);
}

module blank_body() {
    color([0.80, 0.87, 0.96])
    difference() {
        rounded_prism();
        pocket_cone_cut();
        pocket_chamfer_cut();
        if (pry_notch) pry_notch_cut();
    }
}

module magnet_model() {
    color([0.42, 0.45, 0.50])
        translate([0, 0, magnet_outer_depth])
            cylinder(h = magnet_t, d = magnet_d);
}

module full_model() {
    if (coupon)
        intersection() {
            blank_body();
            cylinder(d = coupon_d, h = thickness);
        }
    else
        blank_body();

    if (show_magnet) magnet_model();
}

module top_assembly() {
    if (cutaway) {
        // 只保留 y >= 0 一半，剖切面 y=0 同时穿过磁铁中心和撬取缺口
        intersection() {
            full_model();
            translate([-size, 0, -size]) cube([2 * size, 2 * size, 3 * size]);
        }
    } else {
        full_model();
    }
}

if (view_flip)
    translate([0, 0, thickness]) rotate([180, 0, 0]) top_assembly();
else
    top_assembly();
