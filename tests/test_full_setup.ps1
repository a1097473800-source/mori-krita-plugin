param(
    [Parameter(Mandatory=$true)][string]$Setup,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$ExpectedVersion = '',
    [ValidateSet('Fresh','Custom','Upgrade')][string]$Scenario = 'Fresh'
)
$ErrorActionPreference = 'Stop'
if (-not $ExpectedVersion) {
    $versionFile = Join-Path $PSScriptRoot '..\mori_krita\version.py'
    $versionMatch = [regex]::Match([IO.File]::ReadAllText($versionFile), '(?m)^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"\s*$')
    if (-not $versionMatch.Success) { throw 'Expected release version could not be read.' }
    $ExpectedVersion = $versionMatch.Groups[1].Value
}
$qa = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath (Join-Path $qa 'payload')) { throw 'Use a fresh QA directory.' }
New-Item -ItemType Directory -Path $qa -Force | Out-Null
$profile = Join-Path $qa 'profile'
$resources = Join-Path $profile 'Roaming\krita'
$expectedProgram = Join-Path $profile 'Programs\DROWM'
$recordPath = Join-Path $profile 'Programs\MoriKrita\installation.json'
$arguments = @('--self-test', ('"'+$qa+'"'))
if ($Scenario -eq 'Custom') {
    $expectedProgram = Join-Path $qa '绘图 工具\DROWM'
    $resources = Join-Path $qa '用户资源'
    $arguments += ('"'+$expectedProgram+'"')
} elseif ($Scenario -eq 'Upgrade') {
    $expectedProgram = Join-Path $qa '已有 程序'
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($recordPath)) | Out-Null
    [IO.File]::WriteAllText($recordPath, (@{appRoot=(Join-Path $expectedProgram 'Krita-older')} | ConvertTo-Json))
}
$mori = Join-Path $resources 'pykrita\mori_krita'
New-Item -ItemType Directory -Path (Join-Path $mori '__pycache__'),(Join-Path $profile 'Local') -Force | Out-Null
[IO.File]::WriteAllText((Join-Path $mori 'version.py'), 'VERSION = "0.4.6"')
[IO.File]::WriteAllText((Join-Path $mori '__pycache__\stale.pyc'), 'stale bytecode fixture')
$userData = Join-Path $resources 'fixture-account-and-canvas.json'
[IO.File]::WriteAllText($userData, '{"fixture":"keep existing account and canvas"}')
$userHash = (Get-FileHash -LiteralPath $userData).Hash
$configPath = Join-Path $profile 'Local\kritarc'
[IO.File]::WriteAllText($configPath, "[General]`r`nFixtureSetting=keep`r`n[python]`r`nenable_other_plugin=true`r`nenable_mori_krita=false`r`n")
if ($Scenario -eq 'Custom') {
    [IO.File]::AppendAllText($configPath, ("[Resource]"+[Environment]::NewLine+'ResourceDirectory='+$resources.Replace('\','/')+[Environment]::NewLine))
}
$templatePrefix = 'templates/卓尔谟AIGC模板/'
$preserved = @{}
if ($Scenario -eq 'Upgrade') {
    $group = Join-Path $resources $templatePrefix
    [IO.Directory]::CreateDirectory((Join-Path $group '.source')) | Out-Null
    $originalGroup = Join-Path $PSScriptRoot ('../bundle/' + $templatePrefix)
    $descriptor = 'A1_square_1-1_1024x1024.desktop'
    $presetPath = Join-Path $group $descriptor
    $source = '.source/square_1-1_768x768.kra'
    [IO.File]::WriteAllText($presetPath, ([IO.File]::ReadAllText((Join-Path $originalGroup $descriptor)) + [Environment]::NewLine + '# user customization'))
    Copy-Item -LiteralPath (Join-Path $originalGroup '.source/square_1-1_512x512.kra') -Destination (Join-Path $group $source)
    foreach ($file in @($descriptor, $source)) {
        $preserved[$templatePrefix + $file] = (Get-FileHash -LiteralPath (Join-Path $group $file)).Hash
    }
}
$process = Start-Process -FilePath ([IO.Path]::GetFullPath($Setup)) -ArgumentList $arguments -WindowStyle Hidden -PassThru
$null = $process.Handle
if (-not $process.WaitForExit(360000)) { throw ('Installer QA timed out; see ' + $qa) }
$process.WaitForExit()
if ($process.ExitCode -ne 0) {
    $errorPath = Join-Path $qa 'setup-test-error.txt'
    if (Test-Path -LiteralPath $errorPath) { Get-Content -LiteralPath $errorPath }
    throw ('Installer self-test failed with exit ' + $process.ExitCode)
}
$script:checks = 0
function Assert-Full([bool]$Condition,[string]$Message) {
    if (-not $Condition) { throw ('Full installer: ' + $Message) }
    $script:checks++
}
$manifest = Get-Content -LiteralPath (Join-Path $qa 'payload\bundle-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$record = Get-Content -LiteralPath $recordPath -Raw -Encoding UTF8 | ConvertFrom-Json
Assert-Full ($record.installed -and $record.testOnly) 'Installed into the isolated test profile'
Assert-Full ($record.appRoot -ieq (Join-Path $expectedProgram ('Krita-' + $manifest.build))) 'Selected or previous program folder used'
Assert-Full ($record.resourceRoot -ieq $resources) 'Active Krita resource folder used'
Assert-Full ($record.aigcTemplates -eq 28) 'All 28 templates verified by the installer'
Assert-Full ($record.versions.mori -eq $ExpectedVersion -and $manifest.versions.mori -eq $ExpectedVersion) 'Expected Mori version installed'
Assert-Full ($record.filesVerified -eq $manifest.files.Count) 'Every manifest entry verified by installer'
Assert-Full ((Get-FileHash -LiteralPath $userData).Hash -eq $userHash) 'Existing user data preserved'
$config = [IO.File]::ReadAllText($configPath)
Assert-Full ($config.Contains('FixtureSetting=keep') -and $config.Contains('enable_other_plugin=true')) 'Existing preferences and other plugins preserved'
foreach ($name in @('mori_krita','ai_diffusion','vision_tools')) {
    Assert-Full ($config.Contains(('enable_'+$name+'=true'))) ('Plugin enabled: ' + $name)
}
Assert-Full (-not (Test-Path -LiteralPath (Join-Path $mori '__pycache__\stale.pyc'))) 'Old bytecode removed'
Assert-Full ((Get-AuthenticodeSignature -LiteralPath (Join-Path $record.appRoot 'bin\krita.exe')).Status -eq 'Valid') 'Installed Krita signature remains valid'
Assert-Full (Test-Path -LiteralPath (Join-Path $record.appRoot 'share\krita\windowlayouts\Mori 工作台.kwl')) 'Mori workspace available'
$installedFiles = 0
foreach ($entry in $manifest.files) {
    $relative = [string]$entry.path
    $target = $null
    if ($relative.StartsWith('Krita/')) { $target = Join-Path $record.appRoot $relative.Substring(6) }
    elseif ($relative.StartsWith('plugins/')) { $target = Join-Path (Join-Path $resources 'pykrita') $relative.Substring(8) }
    elseif ($relative.StartsWith('actions/')) { $target = Join-Path (Join-Path $resources 'actions') $relative.Substring(8) }
    elseif ($relative.StartsWith($templatePrefix)) { $target = Join-Path $resources $relative }
    elseif ($relative.StartsWith('licenses/')) { $target = Join-Path $record.appRoot ('bundle-' + $relative) }
    if ($null -ne $target) {
        $expectedHash = if ($preserved.ContainsKey($relative)) { $preserved[$relative] } else { $entry.sha256 }
        Assert-Full ((Get-FileHash -LiteralPath $target).Hash -ieq $expectedHash) ('Installed bytes: ' + $relative)
        $installedFiles++
    }
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $profile 'Shortcuts\Krita.lnk'))
Assert-Full ($shortcut.TargetPath -ieq (Join-Path $record.appRoot 'bin\krita.exe')) 'Shortcut launches the new bundled Krita'
$summary = [ordered]@{
    passed=$true; scenario=$Scenario; assertions=$script:checks; installedFilesVerified=$installedFiles
    setupSelfTest=$true; versions=$record.versions; build=$record.build
    existingUserDataPreserved=$true; oldCacheRemoved=$true
    pluginsEnabled=@('mori_krita','ai_diffusion','vision_tools')
    installedKritaSignature='Valid'; realUserProfileModified=$false
}
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $qa 'summary.json') -Encoding UTF8
$summary | ConvertTo-Json -Depth 5
