param(
    [Parameter(Mandatory = $true)]
    [string]$DocumentPath,
    [Parameter(Mandatory = $true)]
    [string]$OutputDirectory
)

$ErrorActionPreference = "Stop"
$DocumentPath = [IO.Path]::GetFullPath($DocumentPath)
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force $OutputDirectory | Out-Null

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms

$wdStatisticPages = 2
$wdGoToPage = 1
$wdGoToAbsolute = 1
$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $true
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($DocumentPath, $false, $true)
    $word.ActiveWindow.WindowState = 2
    $document.Repaginate()
    $pageCount = $document.ComputeStatistics($wdStatisticPages)

    for ($page = 1; $page -le $pageCount; $page++) {
        $startRange = $document.GoTo($wdGoToPage, $wdGoToAbsolute, $page)
        if ($page -lt $pageCount) {
            $nextRange = $document.GoTo($wdGoToPage, $wdGoToAbsolute, $page + 1)
            $endPosition = $nextRange.Start - 1
        }
        else {
            $endPosition = $document.Content.End - 1
        }
        $pageRange = $document.Range($startRange.Start, $endPosition)
        $pngPath = Join-Path $OutputDirectory ("page-{0:D3}.png" -f $page)
        $pageRange.Select()
        $word.Selection.CopyAsPicture()
        Start-Sleep -Milliseconds 250
        $image = [System.Windows.Forms.Clipboard]::GetImage()
        if ($null -eq $image) {
            throw "No se pudo obtener la imagen de la página $page desde el portapapeles."
        }
        $image.Save($pngPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $image.Dispose()
    }

    Write-Output "PAGES=$pageCount"
    Write-Output "OUTPUT=$OutputDirectory"
}
finally {
    if ($null -ne $document) {
        try { $document.Close($false) } catch {}
    }
    if ($null -ne $word) {
        try { $word.Quit() } catch {}
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
