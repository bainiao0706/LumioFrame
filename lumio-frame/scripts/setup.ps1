# Windows fallback for Codex hosts without a usable Python installation.
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) {
    throw 'LumioFrame requires Windows x64.'
}

$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$engine = Join-Path $codexHome 'toolkits/lumio-frame/runtime/python/python.exe'
if (!(Test-Path -LiteralPath $engine -PathType Leaf)) {
    $engine = Join-Path $codexHome 'toolkits/yua-motion/runtime/python/python.exe'
}
$runner = Join-Path $PSScriptRoot 'run.py'
if (Test-Path -LiteralPath $engine -PathType Leaf) {
    & $engine -B -X utf8 $runner doctor
    if ($LASTEXITCODE) { throw 'Existing engine failed its self-test.' }
    return
}

$items = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'upstream-lock.json') -Encoding UTF8 -Raw | ConvertFrom-Json
$python = @($items | Where-Object { $_.kind -eq 'python' })
if ($python.Count -ne 1 -or $python[0].name -notmatch '^python-[0-9.]+-embed-amd64\.zip$' -or
    $python[0].url -notmatch '^https://www\.python\.org/ftp/python/[0-9.]+/python-[0-9.]+-embed-amd64\.zip$' -or
    $python[0].sha256 -notmatch '^[a-f0-9]{64}$') {
    throw 'Invalid Python lock entry.'
}
$item = $python[0]
$previous = $env:LUMIOFRAME_CACHE
$base = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path
$id = 'lumioframe-' + [guid]::NewGuid().ToString('N')
$work = Join-Path $base $id
New-Item -ItemType Directory -Path $work | Out-Null
try {
    if (!$previous) { $env:LUMIOFRAME_CACHE = $work }
    if (![IO.Path]::IsPathRooted($env:LUMIOFRAME_CACHE)) { throw 'LUMIOFRAME_CACHE must be absolute.' }
    $cache = [IO.Directory]::CreateDirectory($env:LUMIOFRAME_CACHE).FullName
    $cached = Join-Path $cache $item.name
    $archive = Join-Path $work 'bootstrap.zip'
    if (Test-Path -LiteralPath $cached -PathType Leaf) {
        Copy-Item -LiteralPath $cached -Destination $archive
    } else {
        Invoke-WebRequest -Uri $item.url -UseBasicParsing -MaximumRedirection 0 -OutFile $archive
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $item.sha256) {
        throw 'Embedded Python checksum mismatch.'
    }
    if (!(Test-Path -LiteralPath $cached)) { [IO.File]::Copy($archive, $cached) }
    $boot = Join-Path $work 'python'
    Expand-Archive -LiteralPath $archive -DestinationPath $boot
    & (Join-Path $boot 'python.exe') -I -B -X utf8 $runner setup
    if ($LASTEXITCODE) { throw 'Local engine setup failed.' }
} finally {
    $env:LUMIOFRAME_CACHE = $previous
    $folder = Get-Item -LiteralPath $work
    if ($folder.Parent.FullName -eq $base.TrimEnd('\') -and $folder.Name -eq $id -and
        !($folder.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-Item -LiteralPath $folder.FullName -Recurse -Force
    }
}
