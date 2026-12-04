param(
    [Parameter(Mandatory = $true)]
    [string]$DocumentPath
)

$ErrorActionPreference = "Stop"
$DocumentPath = [IO.Path]::GetFullPath($DocumentPath)
$wdStatisticPages = 2
$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($DocumentPath, $false, $true)
    $document.Repaginate()

    $relationshipHeadingCount = 0
    foreach ($paragraph in $document.Paragraphs) {
        $text = $paragraph.Range.Text.Trim([char]13, [char]7, ' ')
        if ($text -eq "Relaciones entre tablas") {
            $relationshipHeadingCount++
        }
    }

    $invalidTables = @()
    for ($index = 1; $index -le $document.Tables.Count; $index++) {
        $table = $document.Tables.Item($index)
        if ($table.Columns.Count -ne 5 -or $table.Rows.Count -lt 2) {
            $invalidTables += $index
        }
    }

    [pscustomobject]@{
        Path = $DocumentPath
        Pages = $document.ComputeStatistics($wdStatisticPages)
        Tables = $document.Tables.Count
        RelationshipSections = $relationshipHeadingCount
        InvalidTables = if ($invalidTables.Count) { $invalidTables -join ',' } else { 'Ninguna' }
        SizeBytes = (Get-Item -LiteralPath $DocumentPath).Length
    } | Format-List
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
