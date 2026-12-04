param(
    [string]$JsonPath = "",
    [string]$OutputPath = "",
    [string]$PdfPath = ""
)

$ErrorActionPreference = "Stop"

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptRoot

if ([string]::IsNullOrWhiteSpace($JsonPath)) {
    $JsonPath = Join-Path $projectRoot "tmp\modelo_fisico_imporcon.json"
}
if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $OutputPath = Join-Path $projectRoot "outputs\modelo_fisico_imporcon.docx"
}
if ([string]::IsNullOrWhiteSpace($PdfPath)) {
    $PdfPath = Join-Path $projectRoot "tmp\modelo_fisico_imporcon_qa.pdf"
}

$JsonPath = [IO.Path]::GetFullPath($JsonPath)
$OutputPath = [IO.Path]::GetFullPath($OutputPath)
$PdfPath = [IO.Path]::GetFullPath($PdfPath)

New-Item -ItemType Directory -Force (Split-Path -Parent $OutputPath) | Out-Null
New-Item -ItemType Directory -Force (Split-Path -Parent $PdfPath) | Out-Null

$data = Get-Content -Raw -LiteralPath $JsonPath -Encoding UTF8 | ConvertFrom-Json

$wdCollapseEnd = 0
$wdAlignParagraphLeft = 0
$wdAlignParagraphCenter = 1
$wdCellAlignVerticalCenter = 1
$wdPageBreak = 7
$wdPaperA4 = 7
$wdOrientLandscape = 1
$wdFormatDocumentDefault = 16
$wdExportFormatPDF = 17
$wdStyleNormal = -1
$wdStyleHeading1 = -2
$wdStyleHeading2 = -3
$wdStyleTitle = -63
$wdFieldPage = 33

$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Add()

    $section = $document.Sections.Item(1)
    $section.PageSetup.PaperSize = $wdPaperA4
    $section.PageSetup.Orientation = $wdOrientLandscape
    $section.PageSetup.TopMargin = 36
    $section.PageSetup.BottomMargin = 36
    $section.PageSetup.LeftMargin = 40
    $section.PageSetup.RightMargin = 40

    $normal = $document.Styles.Item($wdStyleNormal)
    $normal.Font.Name = "Arial"
    $normal.Font.Size = 9
    $normal.Font.Color = 0
    $normal.ParagraphFormat.SpaceAfter = 3
    $normal.ParagraphFormat.LineSpacingRule = 0

    $titleStyle = $document.Styles.Item($wdStyleTitle)
    $titleStyle.Font.Name = "Arial"
    $titleStyle.Font.Size = 20
    $titleStyle.Font.Bold = $true
    $titleStyle.Font.Color = 0
    $titleStyle.ParagraphFormat.Alignment = $wdAlignParagraphCenter
    $titleStyle.ParagraphFormat.SpaceAfter = 10

    $heading1 = $document.Styles.Item($wdStyleHeading1)
    $heading1.Font.Name = "Arial"
    $heading1.Font.Size = 15
    $heading1.Font.Bold = $true
    $heading1.Font.Color = 0
    $heading1.ParagraphFormat.SpaceBefore = 0
    $heading1.ParagraphFormat.SpaceAfter = 8

    $heading2 = $document.Styles.Item($wdStyleHeading2)
    $heading2.Font.Name = "Arial"
    $heading2.Font.Size = 11
    $heading2.Font.Bold = $true
    $heading2.Font.Color = 0
    $heading2.ParagraphFormat.SpaceBefore = 5
    $heading2.ParagraphFormat.SpaceAfter = 3
    $heading2.ParagraphFormat.KeepWithNext = $true

    $selection = $word.Selection
    $selection.Style = $wdStyleTitle
    $selection.TypeText([string]$data.title)
    $selection.TypeParagraph()

    $selection.Style = $wdStyleNormal
    $selection.ParagraphFormat.Alignment = $wdAlignParagraphLeft
    $selection.TypeText("Especificación física de las tablas de negocio implementadas en PostgreSQL. El documento presenta 78 tablas agrupadas por módulo. En la columna Llave se utilizan únicamente PK, FK y PK/FK. Al final de cada módulo se incluye la matriz de relaciones entre tablas.")
    $selection.TypeParagraph()
    $selection.TypeParagraph()

    $moduleIndex = 0
    foreach ($module in $data.modules) {
        if ($moduleIndex -gt 0) {
            $selection.InsertBreak($wdPageBreak)
        }
        $selection.Style = $wdStyleHeading1
        $selection.ParagraphFormat.Alignment = $wdAlignParagraphLeft
        $selection.TypeText([string]$module.name)
        $selection.TypeParagraph()

        foreach ($tableData in $module.tables) {
            $selection.Style = $wdStyleHeading2
            $selection.TypeText([string]$tableData.name)
            $selection.TypeParagraph()

            $rowCount = 1 + @($tableData.columns).Count
            $table = $document.Tables.Add($selection.Range, $rowCount, 5)
            $table.AllowAutoFit = $false
            $table.AutoFitBehavior(0)
            $table.Borders.Enable = 1
            $table.Borders.InsideLineWidth = 2
            $table.Borders.OutsideLineWidth = 4
            $table.Range.Font.Name = "Arial"
            $table.Range.Font.Size = 8.5
            $table.Range.Font.Color = 0
            $table.Range.ParagraphFormat.SpaceAfter = 0
            $table.Range.ParagraphFormat.SpaceBefore = 0
            $table.Range.ParagraphFormat.LineSpacingRule = 0

            $headers = @("Llave", "Columna", "Tipo de dato", "Longitud", "Null")
            for ($columnIndex = 1; $columnIndex -le 5; $columnIndex++) {
                $cell = $table.Cell(1, $columnIndex)
                $cell.Range.Text = $headers[$columnIndex - 1]
                $cell.Range.Font.Bold = $true
                $cell.Range.ParagraphFormat.Alignment = $wdAlignParagraphCenter
                $cell.VerticalAlignment = $wdCellAlignVerticalCenter
                $cell.Shading.BackgroundPatternColor = 14277081
            }
            $table.Rows.Item(1).HeadingFormat = -1
            $table.Rows.Item(1).AllowBreakAcrossPages = 0

            $rowIndex = 2
            foreach ($column in $tableData.columns) {
                $values = @(
                    [string]$column.key,
                    [string]$column.column,
                    [string]$column.data_type,
                    [string]$column.length,
                    [string]$column.null
                )
                for ($columnIndex = 1; $columnIndex -le 5; $columnIndex++) {
                    $cell = $table.Cell($rowIndex, $columnIndex)
                    $cell.Range.Text = $values[$columnIndex - 1]
                    $cell.VerticalAlignment = $wdCellAlignVerticalCenter
                    if ($columnIndex -eq 2) {
                        $cell.Range.ParagraphFormat.Alignment = $wdAlignParagraphLeft
                    }
                    else {
                        $cell.Range.ParagraphFormat.Alignment = $wdAlignParagraphCenter
                    }
                }
                $table.Rows.Item($rowIndex).AllowBreakAcrossPages = 0
                $rowIndex++
            }

            $table.Columns.Item(1).SetWidth(55, 0)
            $table.Columns.Item(2).SetWidth(285, 0)
            $table.Columns.Item(3).SetWidth(175, 0)
            $table.Columns.Item(4).SetWidth(110, 0)
            $table.Columns.Item(5).SetWidth(65, 0)

            $selection.SetRange($table.Range.End, $table.Range.End)
            $selection.TypeParagraph()
            $selection.Style = $wdStyleNormal
            $selection.ParagraphFormat.SpaceAfter = 3
        }

        if (@($module.relationships).Count -gt 0) {
            $selection.Style = $wdStyleHeading2
            $selection.TypeText("Relaciones entre tablas")
            $selection.TypeParagraph()

            $relationshipRows = 1 + @($module.relationships).Count
            $relationshipTable = $document.Tables.Add($selection.Range, $relationshipRows, 5)
            $relationshipTable.AllowAutoFit = $false
            $relationshipTable.AutoFitBehavior(0)
            $relationshipTable.Borders.Enable = 1
            $relationshipTable.Borders.InsideLineWidth = 2
            $relationshipTable.Borders.OutsideLineWidth = 4
            $relationshipTable.Range.Font.Name = "Arial"
            $relationshipTable.Range.Font.Size = 8
            $relationshipTable.Range.Font.Color = 0
            $relationshipTable.Range.ParagraphFormat.SpaceAfter = 0
            $relationshipTable.Range.ParagraphFormat.SpaceBefore = 0
            $relationshipTable.Range.ParagraphFormat.LineSpacingRule = 0

            $relationshipHeaders = @(
                "Tabla origen",
                "Columna FK",
                "Tabla relacionada",
                "Columna referenciada",
                "Cardinalidad"
            )
            for ($columnIndex = 1; $columnIndex -le 5; $columnIndex++) {
                $cell = $relationshipTable.Cell(1, $columnIndex)
                $cell.Range.Text = $relationshipHeaders[$columnIndex - 1]
                $cell.Range.Font.Bold = $true
                $cell.Range.ParagraphFormat.Alignment = $wdAlignParagraphCenter
                $cell.VerticalAlignment = $wdCellAlignVerticalCenter
                $cell.Shading.BackgroundPatternColor = 14277081
            }
            $relationshipTable.Rows.Item(1).HeadingFormat = -1
            $relationshipTable.Rows.Item(1).AllowBreakAcrossPages = 0

            $relationshipRow = 2
            foreach ($relationship in $module.relationships) {
                $relationshipValues = @(
                    [string]$relationship.source_table,
                    [string]$relationship.source_column,
                    [string]$relationship.target_table,
                    [string]$relationship.target_column,
                    [string]$relationship.cardinality
                )
                for ($columnIndex = 1; $columnIndex -le 5; $columnIndex++) {
                    $cell = $relationshipTable.Cell($relationshipRow, $columnIndex)
                    $cell.Range.Text = $relationshipValues[$columnIndex - 1]
                    $cell.Range.ParagraphFormat.Alignment = if ($columnIndex -eq 5) {
                        $wdAlignParagraphCenter
                    }
                    else {
                        $wdAlignParagraphLeft
                    }
                    $cell.VerticalAlignment = $wdCellAlignVerticalCenter
                }
                $relationshipTable.Rows.Item($relationshipRow).AllowBreakAcrossPages = 0
                $relationshipRow++
            }

            $relationshipTable.Columns.Item(1).SetWidth(155, 0)
            $relationshipTable.Columns.Item(2).SetWidth(135, 0)
            $relationshipTable.Columns.Item(3).SetWidth(155, 0)
            $relationshipTable.Columns.Item(4).SetWidth(155, 0)
            $relationshipTable.Columns.Item(5).SetWidth(90, 0)

            $selection.SetRange($relationshipTable.Range.End, $relationshipTable.Range.End)
            $selection.TypeParagraph()
            $selection.Style = $wdStyleNormal
            $selection.ParagraphFormat.SpaceAfter = 3
        }
        $moduleIndex++
    }

    $footer = $section.Footers.Item(1).Range
    $footer.Text = "Modelo físico IMPORCON   |   Página "
    $footer.ParagraphFormat.Alignment = $wdAlignParagraphCenter
    $footer.Font.Name = "Arial"
    $footer.Font.Size = 8
    $footer.Font.Color = 8421504
    $footer.Collapse($wdCollapseEnd)
    $null = $footer.Fields.Add($footer, $wdFieldPage)

    $document.SaveAs2($OutputPath, $wdFormatDocumentDefault)
    $document.ExportAsFixedFormat($PdfPath, $wdExportFormatPDF)
    $document.Close($false)
    $document = $null
    $word.Quit()
    $word = $null

    Write-Output "DOCX=$OutputPath"
    Write-Output "PDF=$PdfPath"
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
