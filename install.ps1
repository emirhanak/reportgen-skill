# Installs the skill for every project of this user. Run: powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = 'Stop'
$target = Join-Path $HOME '.claude\skills\reportgen-skill'
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { throw 'Python 3.10 or newer is required: https://www.python.org/downloads/' }
if ((Resolve-Path $PSScriptRoot).Path -ne $target) {
    New-Item -ItemType Directory -Force $target | Out-Null
    foreach ($item in 'SKILL.md', 'LICENSE', 'NOTICE.md', 'requirements.txt', 'assets', 'examples', 'references', 'scripts', 'tests', 'themes', 'commands', 'install.ps1', 'install.sh') {
        Copy-Item (Join-Path $PSScriptRoot $item) $target -Recurse -Force
    }
}
# Short commands: /report, /rapor and /reportgen open the same skill as /reportgen-skill.
$commands = Join-Path $HOME '.claude\commands'
New-Item -ItemType Directory -Force $commands | Out-Null
foreach ($file in Get-ChildItem (Join-Path $PSScriptRoot 'commands') -Filter *.md) {
    $place = Join-Path $commands $file.Name
    if ((Test-Path $place) -and -not (Select-String -Path $place -Pattern 'reportgen-skill' -Quiet)) {
        Write-Warning "Kept your own command: $place"
        continue
    }
    Copy-Item $file.FullName $place -Force
}
& python -m pip install --quiet --disable-pip-version-check -r (Join-Path $target 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
& python (Join-Path $target 'scripts\report.py') doctor
if ($LASTEXITCODE -ne 0) { throw 'The check above found a problem.' }
Write-Host "Installed: $target"
