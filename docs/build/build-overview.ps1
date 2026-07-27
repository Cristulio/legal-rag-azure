# Rebuild legal-rag-overview.pdf (landscape architecture & value deck).
# Requires pandoc + Chrome/Edge. Usage: pwsh docs/build/build-overview.ps1
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$docs = Split-Path -Parent $here
$md   = Join-Path $docs 'legal-rag-overview.md'
$html = Join-Path $here 'legal-rag-overview.html'
$pdf  = Join-Path $docs 'legal-rag-overview.pdf'

pandoc $md -f markdown+fenced_divs -t html5 --standalone --embed-resources `
  --resource-path $docs `
  --template (Join-Path $here 'template-overview.html') `
  --css (Join-Path $here 'overview.css') -o $html

$browser = $null
foreach ($p in @(
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")) {
  if (Test-Path $p) { $browser = $p; break }
}
if (-not $browser) { throw 'No Chrome/Edge found.' }

if (Test-Path $pdf) { Remove-Item $pdf }
$uri = 'file:///' + ($html -replace '\\', '/')
& $browser --headless --disable-gpu --no-sandbox --no-pdf-header-footer --print-to-pdf="$pdf" $uri 2>&1 | Out-Null
$n = 0
while (-not (Test-Path $pdf) -and $n -lt 30) { Start-Sleep -Milliseconds 500; $n++ }
Start-Sleep -Milliseconds 800
if (Test-Path $pdf) { "PDF built: {0:N0} KB" -f ((Get-Item $pdf).Length / 1KB) } else { throw 'PDF not produced.' }
