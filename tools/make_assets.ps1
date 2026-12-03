# Cuts and scales the CC0 sprite sheets of steb-git/stadiacon-inputoverlay into small packs.
# usage: make_assets.ps1 <folder with the *_solid sheets as clearly-white.png ...> <assets folder>
param([string]$Source, [string]$Assets)
Add-Type -AssemblyName System.Drawing
$els = (Get-Content "$Assets\layout.json" -Raw | ConvertFrom-Json).elements
$sprites = @()
foreach ($e in $els) {
    $x, $y, $w, $h = $e.mapping
    if ($e.id -eq 'body' -or $e.id -eq 'right_stick') { continue }
    if ($e.id -eq 'dpad') {
        $n = 'center', 'left', 'right', 'up', 'down', 'up_left', 'up_right', 'down_left', 'down_right'
        for ($i = 1; $i -lt 9; $i++) { $sprites += , @("dpad_$($n[$i])", ($x + $i * ($w + 3)), $y, $w, $h, $e.pos[0], $e.pos[1]) }
    } elseif ($e.id -eq 'left_stick') {
        $sprites += , @('stick', $x, $y, $w, $h, 0, 0)
        $sprites += , @('stick_down', $x, ($y + $h + 3), $w, $h, 0, 0)
    } else { $sprites += , @($e.id, $x, ($y + $h + 3), $w, $h, $e.pos[0], $e.pos[1]) }
}
$body = $els | Where-Object { $_.id -eq 'body' }
function Copy-Part($g, $img, $sx, $sy, $sw, $sh, $dx, $dy, $dw, $dh) {
    $g.DrawImage($img, (New-Object Drawing.Rectangle $dx, $dy, $dw, $dh), $sx, $sy, $sw, $sh, 'Pixel')
}
$index = @{}
foreach ($size in 120, 160, 240, 320) {
    $k = $size / 2032.0
    foreach ($color in 'clearly-white', 'just-black', 'wasabi', 'night-blue', 'ghost') {
        $img = [Drawing.Bitmap]::FromFile("$Source\$color.png")
        $full = New-Object Drawing.Bitmap 2032, 1325
        $g = [Drawing.Graphics]::FromImage($full)
        Copy-Part $g $img 1 1 2032 1325 0 0 2032 1325
        foreach ($e in $els) {
            if ($e.id -in 'body', 'left_stick', 'right_stick') { continue }
            $x, $y, $w, $h = $e.mapping
            Copy-Part $g $img $x $y $w $h $e.pos[0] $e.pos[1] $w $h
        }
        $g.Dispose()
        $bh = [int][Math]::Round(1325 * $k)
        $out = New-Object Drawing.Bitmap $size, ($bh + 4 * $size)
        $g = [Drawing.Graphics]::FromImage($out)
        $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'HighQuality'; $g.CompositingMode = 'SourceCopy'
        Copy-Part $g $full 0 0 2032 1325 0 0 $size $bh
        $map = @{ body = @(0, 0, $size, $bh, 0, 0) }
        $cx = 0; $cy = $bh + 2; $row = 0
        foreach ($s in $sprites) {
            $name, $sx, $sy, $w, $h, $px, $py = $s
            $dw = [Math]::Max(1, [int][Math]::Round($w * $k)); $dh = [Math]::Max(1, [int][Math]::Round($h * $k))
            if ($cx + $dw -gt $size) { $cx = 0; $cy += $row + 2; $row = 0 }
            Copy-Part $g $img $sx $sy $w $h $cx $cy $dw $dh
            $map[$name] = @($cx, $cy, $dw, $dh, [int][Math]::Round($px * $k), [int][Math]::Round($py * $k))
            $cx += $dw + 2; $row = [Math]::Max($row, $dh)
        }
        $g.Dispose()
        $crop = $out.Clone((New-Object Drawing.Rectangle 0, 0, $size, ($cy + $row)), $out.PixelFormat)
        $crop.Save("$Assets\$color-$size.png")
        $crop.Dispose(); $out.Dispose(); $full.Dispose(); $img.Dispose()
        $index["$size"] = $map
    }
}
$json = $index | ConvertTo-Json -Depth 5 -Compress
[IO.File]::WriteAllText("$Assets\sprites.json", $json, (New-Object Text.UTF8Encoding $false))
