use <sculpt_masks.scad>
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
