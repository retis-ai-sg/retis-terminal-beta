# The Windows half of scripts/build_windows_over_ssh.py: run by Windows PowerShell 5.1 on the owner's Windows PC, in
# the folder the Mac copied source.tar.gz, kit.tar.gz, build.json and this file into. It builds the installer from that
# kit with build_desktop_app.py, as CI's windows job does, then runs that job's checks that install nothing: no
# python.exe left, the renamed Python's version information and library, the tray app's languages. The installing
# checks stay with CI's hosted windows-2022 job. Everything it makes stays in this folder; out\ is what the Mac fetches.
# Retis Forum (build.json's app: forum) is built the same way with build_forum_desktop_app.py, and has checks of its own.
#
#   powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File build_over_ssh.ps1
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$work = $PSScriptRoot
$settings = Get-Content -Raw -Encoding UTF8 (Join-Path $work 'build.json') | ConvertFrom-Json
$version = [string]$settings.version
$forum = $settings.app -eq 'forum'
$named = if ($forum) { @{ product = 'Retis Forum'; program = 'RetisForum.exe'; words = 'RetisForum.Words'; setup = 'Retis-Forum-Setup'; builder = 'build_forum_desktop_app.py'; cache = 'retis-forum-build' } }
  else { @{ product = 'Retis Terminal'; program = 'RetisTerminal.exe'; words = 'Retis.Words'; setup = 'Retis-Terminal-Setup'; builder = 'build_desktop_app.py'; cache = 'retis-terminal-build' } }
$out = Join-Path $work 'out'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$checks = New-Object System.Collections.Generic.List[string]
function Say([string]$line) { Write-Output $line; $checks.Add($line) }
function Fail([string]$line) { $checks.Add("FAILED: $line"); Save-Checks; throw $line }
function Save-Checks { [IO.File]::WriteAllLines((Join-Path $out 'checks.txt'), $checks, (New-Object Text.UTF8Encoding $false)) }
# A program's own messages on stderr are not PowerShell errors: only its exit code says it failed.
function Native { $ErrorActionPreference = 'Continue'; $program, $rest = $args; & $program @rest }
function Save-Json($value, [string]$name) {
  [IO.File]::WriteAllText((Join-Path $out $name), ($value | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))
}

# An SSH session is not use to Windows, so a PC may idle to sleep in the middle of a build. Keep it awake until this
# ends: the system, and the display too, because a Modern Standby (S0) laptop goes to standby when its display turns
# off. Then start its idle times again from that moment, so that the Mac can still fetch out\ and remove this folder.
# If the build fails, the same is done before the error ends it. A closed lid or the power button still sleeps it.
Add-Type -Namespace RetisBuild -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
function Stay-Awake {  # ES_CONTINUOUS (0x80000000) + SYSTEM + DISPLAY_REQUIRED, in decimal:
  # PowerShell 5.1 reads such a hex literal as a negative Int32. 0 back means Windows refused.
  if ([RetisBuild.Power]::SetThreadExecutionState(2147483651)) { Say 'The PC stays awake while it builds' }
  else { Say 'Windows did not let this keep the PC awake; it may sleep while it builds' } }
function Let-Sleep { [void][RetisBuild.Power]::SetThreadExecutionState(2147483648); [void][RetisBuild.Power]::SetThreadExecutionState(3) }
trap { Let-Sleep; break }
Stay-Awake

# The tools build_desktop_app.py looks for (find_csc, find_iscc) and the Python that runs it, said before anything runs.
# --python names a command (py -3.12) or a python.exe, by a full path or one under this account's home folder.
$python = @($settings.python)
$python[0] = [Environment]::ExpandEnvironmentVariables($python[0])
if (-not [IO.Path]::IsPathRooted($python[0]) -and (Test-Path -PathType Leaf (Join-Path $env:USERPROFILE $python[0]))) {
  $python[0] = Join-Path $env:USERPROFILE $python[0] }
$pythonVersion = Native @python -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
if ($LASTEXITCODE) { Fail "no Python from: $($python -join ' ')" }
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
$iscc = @((Get-Command iscc -ErrorAction SilentlyContinue).Source,
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$netRelease = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -ErrorAction SilentlyContinue).Release
$innoEntry = Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1',
  'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1',
  'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup *_is1' -ErrorAction SilentlyContinue | Select-Object -First 1
$windows = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$tools = [ordered]@{
  windows = "$($windows.ProductName) $($windows.DisplayVersion) build $($windows.CurrentBuild)"
  python = $pythonVersion; csc = $(if (Test-Path $csc) { $csc } else { $null }); netFrameworkRelease = $netRelease
  iscc = $iscc; innoSetup = $innoEntry.DisplayVersion
  tar = (Get-Command tar.exe -ErrorAction SilentlyContinue).Source
}
Save-Json $tools 'tools.json'
Say "Windows: $($tools.windows); Python $pythonVersion; .NET Framework release $netRelease; Inno Setup $($tools.innoSetup)"
if ($pythonVersion -notlike '3.12.*') { Fail "the build runs on Python 3.12, as CI's does; this is $pythonVersion" }
if (-not $tools.csc) { Fail 'no csc.exe from .NET Framework 4.x' }
if ($netRelease -lt 528040) { Fail ".NET Framework 4.8 is needed; release $netRelease is older" }
if (-not $iscc) { Fail 'no Inno Setup 6 (ISCC.exe)' }
if (-not $tools.tar) { Fail 'no tar.exe' }

# The source (only the files the Windows build reads) and the kit, unpacked fresh each run.
foreach ($name in 'src', 'kit') {
  New-Item -ItemType Directory -Force -Path (Join-Path $work $name) | Out-Null
  Native tar.exe -xzf (Join-Path $work "$name.tar.gz") -C (Join-Path $work $name)
  if ($LASTEXITCODE) { Fail "could not unpack $name.tar.gz" }
}
if ((Get-ChildItem (Join-Path $work 'src')).Count -eq 0) { Fail 'the source archive was empty' }
$kitDetails = Get-Content -Raw -Encoding UTF8 (Join-Path $work 'kit\package-manifest.json') | ConvertFrom-Json
Say "Kit: version $($kitDetails.version), $(@($kitDetails.files.PSObject.Properties).Count) files"

# Its own virtual environment beside the work folders, kept between builds, with Pillow as CI's job installs it.
$venv = Join-Path (Split-Path $work -Parent) "venv-$pythonVersion"
if (-not (Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
  Native @python -m venv $venv
  if ($LASTEXITCODE) { Fail 'could not make the virtual environment' }
}
$py = Join-Path $venv 'Scripts\python.exe'
Native $py -m pip install --quiet --disable-pip-version-check pillow
if ($LASTEXITCODE) { Fail 'pip could not install Pillow' }

# The build itself: the builder's JSON report is its last lines on stdout.
$env:PYTHONDONTWRITEBYTECODE = '1'; $env:PROMPITS_ENV_FILE = 'none'; $env:PYTHON_DOTENV_DISABLED = '1'
$dist = Join-Path $work 'dist'
$cache = Join-Path $env:USERPROFILE ".cache\$($named.cache)"
$started = Get-Date
Native $py -X utf8 (Join-Path $work "src\scripts\$($named.builder)") --platform windows --payload (Join-Path $work 'kit') `
  --version $version --output $dist --cache $cache | Tee-Object -Variable report
$code = $LASTEXITCODE
[IO.File]::WriteAllText((Join-Path $out 'build-report.txt'), ($report -join "`n"), (New-Object Text.UTF8Encoding $false))
if ($code) { Fail "$($named.builder) stopped ($code)" }
Say ("Built in {0:n0} s" -f ((Get-Date) - $started).TotalSeconds)

$app = Join-Path $dist "windows\$($named.product)"
$setup = Get-Item (Join-Path $dist "$($named.setup)-$version.exe") -ErrorAction SilentlyContinue
if (-not $setup) { Fail "no $($named.setup)-$version.exe" }

# CI's check: the bundled Python carries Retis names, icon and version information.
if ((Test-Path "$app\python\python.exe") -or (Test-Path "$app\python\pythonw.exe")) { Fail 'the app still carries python.exe or pythonw.exe' }
foreach ($name in 'RetisRuntime', 'RetisRuntimeW') {
  $info = (Get-Item "$app\python\$name.exe").VersionInfo
  Say "${name}: $($info.FileDescription) / $($info.ProductName) / $($info.CompanyName) $($info.ProductVersion)"
  if ($info.FileDescription -ne $named.product -or $info.ProductName -ne $named.product -or
      $info.CompanyName -ne 'Retis AI Pte Ltd' -or $info.OriginalFilename -ne "$name.exe" -or
      $info.ProductVersion -ne $version -or $info.LegalCopyright -notmatch 'Python Software Foundation') {
    Fail "$name.exe does not carry its Retis version information" }
}
$where = Native "$app\python\RetisRuntime.exe" -I -c "import sys; print(sys.executable); print(sys.prefix)"
if ($LASTEXITCODE -or $where[0] -notlike '*\RetisRuntime.exe' -or $where[1] -notlike '*\python') { Fail 'the renamed Python does not find its own library' }
Say 'The renamed Python finds its own library'
# The Terminal's own program for its MAS Manager's start at login; Retis Forum's Run entry starts RetisRuntimeW.exe.
$launchers = if ($forum) { @{ 'RetisForum.exe' = 'Retis Forum' } } else { @{ 'RetisMASManager.exe' = 'Retis MAS Manager' } }
foreach ($name in $launchers.Keys) {
  $launcher = (Get-Item "$app\$name").VersionInfo
  if ($launcher.FileDescription -ne $launchers[$name] -or $launcher.ProductName -ne $launchers[$name] -or
      $launcher.CompanyName -ne 'Retis AI Pte Ltd' -or $launcher.ProductVersion -ne $version) { Fail "$name does not carry its name, publisher and version" }
  Say "${name}: $($launcher.FileDescription) / $($launcher.CompanyName) $($launcher.ProductVersion)"
}

# CI's check: the tray app's language for each Windows display language (Windows PowerShell runs on .NET Framework, as
# the tray app does; loading it runs none of its code but the method asked).
$tray = [Reflection.Assembly]::LoadFrom((Resolve-Path "$app\$($named.program)").Path)
$languageOf = $tray.GetType($named.words, $true).GetMethod('LanguageOf')
$expected = [ordered]@{ 'zh-TW' = 'zh-Hant'; 'zh-HK' = 'zh-Hant'; 'zh-MO' = 'zh-Hant'; 'zh-CN' = 'zh-Hans'; 'zh-SG' = 'zh-Hans'; 'ja-JP' = 'en'; 'es-ES' = 'en'; 'fr-FR' = 'en'; 'en-US' = 'en' }
foreach ($name in $expected.Keys) {
  $language = $languageOf.Invoke($null, [object[]]@([Globalization.CultureInfo]::GetCultureInfo($name)))
  if ($language -ne $expected[$name]) { Fail "the tray app shows $language for $name, not $($expected[$name])" }
}
Say 'The tray app picks its language for all 9 display languages'

# Retis Forum's own checks, asked of the built program in the same way: what its windows may load and use, and the page
# it gives them; then its controller on this Windows, with a state folder of its own and nothing sent anywhere.
if ($forum) {
  $rules = $tray.GetType('RetisForum.Rules', $true); $site = 'https://forum.example.test'; $here = 'http://127.0.0.1:50123'
  $asked = @(
    @('Opens', @($site, "$site/a", $false), 'here'), @('Opens', @($site, "$site.example.org/", $false), 'browser'),
    @('Opens', @($site, 'https://forum.example.test@example.org/', $false), 'browser'), @('Opens', @($site, 'https://example.org/', $true), 'nowhere'),
    @('Opens', @($site, 'http://forum.example.test/', $true), 'nowhere'), @('Opens', @($site, 'file:///C:/Windows/', $false), 'nowhere'),
    @('Opens', @($site, 'ms-settings:privacy', $false), 'nowhere'), @('Opens', @($here, 'http://127.0.0.1:50124/', $true), 'nowhere'),
    @('Media', @($true, $site, "$site/page"), $true), @('Media', @($true, $site, 'https://example.org/'), $false), @('Media', @($false, $here, "$here/"), $false),
    @('Origin', @('http://forum.example.test/'), ''), @('Origin', @("$here/page/"), $here),
    @('Page', @('/manager'), $true), @('Page', @('//example.org'), $false), @('Page', @('/a/../b'), $false))
  foreach ($ask in $asked) {
    $said = $rules.GetMethod($ask[0]).Invoke($null, [object[]]$ask[1])
    if ($said -ne $ask[2]) { Fail "$($ask[0]) of $($ask[1] -join ' ') answers $said, not $($ask[2])" }
  }
  Say "Its windows' rules answer all $($asked.Count) questions as they should"
  $page = $tray.GetType('RetisForum.ContainerPage', $true)
  $html = $page.GetMethod('Page').Invoke($null, [object[]]@($true, '</script><b>', 'dark', 'NONCE'))
  if ($html.Contains('{{') -or $html.Contains('</script><b>') -or -not $html.Contains("nonce=`"NONCE`"")) { Fail 'the container page is not filled in' }
  if ($page.GetMethod('Headers').Invoke($null, [object[]]@($false, 'NONCE')) -notmatch 'camera=\(\), microphone=\(\), display-capture=\(\)') {
    Fail "a local page's window lets it use the camera, the microphone or the screen" }
  Say 'The container page is in the program, filled in, and only the Forum window may use a call''s devices'
  $env:RETIS_FORUM_STATE = Join-Path $work 'state'
  $answer = '{"identifier": "", "password": ""}' | & "$app\python\RetisRuntime.exe" -I "$app\kit\retis_forum.py" sign-in | Select-Object -Last 1 | ConvertFrom-Json
  if (-not $answer.code) { Fail 'the controller did not refuse an empty sign-in' }
  $answer = Native "$app\python\RetisRuntime.exe" -I "$app\kit\retis_forum.py" status | Select-Object -Last 1 | ConvertFrom-Json
  if ($answer.error -or -not $answer.forum) { Fail "the controller's status says: $($answer.error)" }
  Remove-Item Env:RETIS_FORUM_STATE
  Say "Its controller answers: the Forum is $($answer.forum)"
}

# What the Mac compares with CI: the installer and every file the installer carries, with size and SHA-256.
$files = [ordered]@{}
foreach ($file in Get-ChildItem -Recurse -File $app | Sort-Object FullName) {
  $files[$file.FullName.Substring($app.Length + 1).Replace('\', '/')] = [ordered]@{
    size = $file.Length; sha256 = (Get-FileHash -Algorithm SHA256 $file.FullName).Hash.ToLower() }
}
# Inno Setup writes the installer's version fields into fixed-width slots padded with spaces (CI's installer too).
$setupInfo = $setup.VersionInfo
function Field($value) { if ($value) { $value.Trim() } else { '' } }
Save-Json ([ordered]@{
  version = $version; installer = $setup.Name; size = $setup.Length
  sha256 = (Get-FileHash -Algorithm SHA256 $setup.FullName).Hash.ToLower()
  productVersion = Field $setupInfo.ProductVersion; fileVersion = Field $setupInfo.FileVersion
  productName = Field $setupInfo.ProductName; companyName = Field $setupInfo.CompanyName; tools = $tools; files = $files
}) 'windows-build.json'
Copy-Item $setup.FullName, "$($setup.FullName).sha256" $out
Say "Installer: $($setup.Name), $($setup.Length) bytes, $($files.Count) files in the app"
Save-Checks
Let-Sleep
