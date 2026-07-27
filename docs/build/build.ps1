# Rebuild legal-rag-pipeline-plan.pdf from its markdown source.
# Requires: pandoc, and Chrome or Edge for headless PDF printing.
# Usage:  pwsh docs/build/build.ps1

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$docs = Split-Path -Parent $here
$md   = Join-Path $docs 'legal-rag-pipeline-plan.md'
$html = Join-Path $here 'legal-rag-pipeline-plan.html'
$pdf  = Join-Path $docs 'legal-rag-pipeline-plan.pdf'

# 1. Markdown -> standalone, self-contained HTML (SVG + CSS inlined).
pandoc $md -f markdown+fenced_divs -t html5 --standalone --embed-resources `
  --resource-path $docs `
  --template (Join-Path $here 'template.html') `
  --css (Join-Path $here 'pdf.css') `
  -o $html

# 2. HTML -> PDF via headless Chrome/Edge. Print returns before the file lands,
#    so poll for it rather than trusting the exit.
$browser = $null
foreach ($p in @(
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")) {
  if (Test-Path $p) { $browser = $p; break }
}
if (-not $browser) { throw 'No Chrome/Edge found for PDF printing.' }

if (Test-Path $pdf) { Remove-Item $pdf }
$uri = 'file:///' + ($html -replace '\\', '/')
& $browser --headless --disable-gpu --no-sandbox --no-pdf-header-footer --print-to-pdf="$pdf" $uri 2>&1 | Out-Null

$n = 0
while (-not (Test-Path $pdf) -and $n -lt 30) { Start-Sleep -Milliseconds 500; $n++ }
Start-Sleep -Milliseconds 800
if (Test-Path $pdf) { "PDF built: {0:N0} KB" -f ((Get-Item $pdf).Length / 1KB) }
else { throw 'PDF was not produced.' }
