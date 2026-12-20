# Build a new local candidate. No commit, tag, upload or changes to existing versions.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+(\.\d+)?$')][string]$Version,
    [Parameter(Mandatory)][string]$Work,
    [string]$Inputs,
    [string]$RuntimeZip,
    [switch]$OfflineNuGet
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pin = Join-Path $root "versions\$Version"
if (Test-Path -LiteralPath $pin) { throw 'Version already pinned. Use a new version.' }
if (Test-Path -LiteralPath $Work) { throw 'Choose a new work folder.' }
$Work = (New-Item -ItemType Directory -Path $Work).FullName
$upstream = 'jinganwushideng/deadlock-translate'
$source = "DeadlockTranslate-$Version-source.zip"
$windows = "DeadlockTranslate-$Version-win-x64.zip"
$spec = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root 'runtime\runtime-lock.json') | ConvertFrom-Json
$release = gh api "repos/$upstream/releases/tags/v$Version" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $release.draft -or $release.prerelease -or $release.tag_name -ne "v$Version") { throw 'Expected published Full release.' }
$hashes = @{}
foreach ($name in $source,$windows) {
    $item = @($release.assets | Where-Object name -eq $name)
    if ($item.Count -ne 1 -or $item[0].digest -notmatch '^sha256:[a-f0-9]{64}$') { throw "Missing digest for $name" }
    $hashes[$name] = $item[0].digest.Substring(7)
}
if (!$Inputs) {
    $Inputs = Join-Path $Work 'inputs'
    gh release download "v$Version" -R $upstream --dir $Inputs --pattern $source --pattern $windows
    if ($LASTEXITCODE -ne 0) { throw 'Download failed.' }
}
if (!$RuntimeZip) {
    $RuntimeZip = Join-Path $Work $spec.official.file
    Invoke-WebRequest -UseBasicParsing -Uri $spec.official.urls[0] -OutFile $RuntimeZip
}
$dist = Join-Path $Work 'dist'
$stage = Join-Path $Work 'stage'
$options = @()
if ($OfflineNuGet) { $options += '--offline' }
python -B (Join-Path $PSScriptRoot 'build.py') --version $Version --source-sha256 $hashes[$source] --win-sha256 $hashes[$windows] --inputs $Inputs --runtime-zip $RuntimeZip --out $dist @options
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
$verify = Join-Path $Work 'verify'
New-Item -ItemType Directory -Path "$verify\versions\$Version","$verify\tools","$verify\runtime" | Out-Null
Copy-Item -Path "$PSScriptRoot\*.py" -Destination "$verify\tools"
Copy-Item -LiteralPath "$root\runtime\runtime-files.json" -Destination "$verify\runtime"
Copy-Item -LiteralPath "$dist\manifest.json" -Destination "$verify\versions\$Version"
python -B "$verify\tools\stage.py" --version $Version --inputs $dist --out $stage
if ($LASTEXITCODE -ne 0) { throw 'Staging failed.' }
node "$stage\electron\smoke.cjs"
if ($LASTEXITCODE -ne 0) { throw 'Smoke test failed.' }
Write-Output "Verified local candidate at $dist. Review before pinning or publishing."
