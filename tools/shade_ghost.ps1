# Makes the Ghost Transparent packs visible on white: a gray body, and darker pressed buttons.
# Run once after make_assets.ps1. usage: shade_ghost.ps1 <assets folder>
param([string]$Assets)
Add-Type -AssemblyName System.Drawing
$index = [IO.File]::ReadAllText("$Assets\sprites.json") | ConvertFrom-Json
foreach ($size in '120', '160', '240', '320') {
    $file = "$Assets\ghost-$size.png"
    $src = [Drawing.Bitmap]::FromFile($file); $img = New-Object Drawing.Bitmap $src; $src.Dispose()
    foreach ($p in $index.$size.PSObject.Properties) {
        if ($p.Name -like 'stick*') { continue }
        $x0, $y0, $w, $h = $p.Value[0..3]
        for ($y = $y0; $y -lt $y0 + $h; $y++) {
            for ($x = $x0; $x -lt $x0 + $w; $x++) {
                $c = $img.GetPixel($x, $y); $a = $c.A
                if ($a -eq 0) { continue }
                if ($p.Name -eq 'body') {
                    $k = $a / 255.0; $base = 150 * (1 - $k)
                    $rgb = foreach ($v in $c.R, $c.G, $c.B) { [int]($v * $k + $base) }
                    $alpha = [Math]::Min(255, $a * 4)
                } else {
                    $rgb = foreach ($v in $c.R, $c.G, $c.B) { [int]($v * 0.25) }
                    $alpha = $a
                }
                $img.SetPixel($x, $y, [Drawing.Color]::FromArgb($alpha, $rgb[0], $rgb[1], $rgb[2]))
            }
        }
    }
    $img.Save($file); $img.Dispose()
}
