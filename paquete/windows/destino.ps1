# Dice en que carpeta instalar. Si ya hay una instalacion (la del icono del Escritorio), se actualiza esa misma.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$dest = Join-Path $env:USERPROFILE 'Canal Central'
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Canal Central.lnk'
if (Test-Path -LiteralPath $lnk) {
    $old = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).WorkingDirectory
    if ($old -and (Test-Path -LiteralPath (Join-Path $old 'app\server.py'))) { $dest = $old }
}
Write-Output $dest
