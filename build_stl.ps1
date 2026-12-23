# 一键导出冰箱贴白坯正式 STL 与三档配合试片 STL
# 用法：powershell -ExecutionPolicy Bypass -File .\build_stl.ps1
$ErrorActionPreference = "Stop"

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$scad = Join-Path $here "fridge_magnet_blank.scad"

# 优先使用 openscad.com（带控制台输出），兼容 PATH 中的 openscad
$osc = $null
$candidates = @(
    "C:\Program Files\OpenSCAD\openscad.com",
    "C:\Program Files (x86)\OpenSCAD\openscad.com"
)
foreach ($c in $candidates) {
    if (Test-Path $c) { $osc = $c; break }
}
if (-not $osc) {
    $cmd = Get-Command "openscad.com" -ErrorAction SilentlyContinue
    if (-not $cmd) { $cmd = Get-Command "openscad.exe" -ErrorAction SilentlyContinue }
    if (-not $cmd) { $cmd = Get-Command "openscad" -ErrorAction SilentlyContinue }
    if ($cmd) { $osc = $cmd.Source }
}
if (-not $osc) { throw "找不到 OpenSCAD，请确认已安装或加入 PATH。" }

Write-Host "使用 OpenSCAD: $osc"

function Export-Stl([string]$out, [string[]]$defs) {
    $outPath = Join-Path $here $out
    $args = @()
    foreach ($d in $defs) { $args += "-D"; $args += $d }
    $args += @("-o", $outPath, $scad)
    & $osc @args
    if ($LASTEXITCODE -ne 0) { throw "导出失败: $out" }
    Write-Host "已导出: $out"
}

Export-Stl "fridge_magnet_blank.stl" @()
Export-Stl "fit_test_A_tight.stl" @("coupon=true", "fit_adjust=-0.05")
Export-Stl "fit_test_B_std.stl"   @("coupon=true", "fit_adjust=0")
Export-Stl "fit_test_C_loose.stl" @("coupon=true", "fit_adjust=0.05")

Write-Host "全部 STL 导出完成。"
