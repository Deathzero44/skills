#requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Connect','Locate','Check','Status','Preview','Send','Resume',
                 'Feedback','FeedbackStats','WeeklyPreview','Weekly')]
    [string]$Action,
    [string]$ProjectRoot,
    [ValidateRange(1,100)][int]$MaxAccounts,
    [ValidatePattern('^\d{4}-\d{2}-\d{2}$')][string]$Date,
    [ValidatePattern('^[0-9]{1,3}$')][string]$Item,
    [ValidateSet('useful','not_useful','save','more','less')][string]$Rating,
    [ValidateSet('received','missing')][string]$Receipt
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw '本机项目模式需要 Windows。' }
$state = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'XIntelSecure'
$binding = Join-Path $state 'x-intelligence.json'
$allowed = @{
    Connect = @('ProjectRoot')
    Preview = @('MaxAccounts')
    Resume = @('Date','Receipt')
    Feedback = @('Date','Item','Rating')
}
foreach ($key in 'ProjectRoot','MaxAccounts','Date','Item','Rating','Receipt') {
    if ($PSBoundParameters.ContainsKey($key) -and $key -notin @($allowed[$Action])) {
        throw "操作 $Action 不接受参数 $key。"
    }
}
function Assert-TrustedPath([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '不允许重解析路径。' }
    $trusted = @('S-1-5-18','S-1-5-32-544',[Security.Principal.WindowsIdentity]::GetCurrent().User.Value)
    $acl = Get-Acl -LiteralPath $Path
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin $trusted) {
        throw '本机项目所有者异常。'
    }
    foreach ($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
        if ($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin $trusted) {
            throw '本机项目权限不符合专用启动器的要求。'
        }
    }
}
if ($Action -ne 'Connect' -and -not (Test-Path -LiteralPath $binding -PathType Leaf)) {
    if ($Action -ne 'Locate') { throw '尚未绑定本机项目。' }
    [pscustomobject]@{connected=$false} | ConvertTo-Json -Compress
    return
}
Assert-TrustedPath $state
if ($Action -eq 'Connect') {
    if (-not $ProjectRoot -or (Test-Path -LiteralPath $binding)) {
        throw '首次绑定需指定可信项目的完整路径。已有绑定不会被覆盖。'
    }
} else {
    Assert-TrustedPath $binding
    $settings = Get-Content -LiteralPath $binding -Raw -Encoding utf8 | ConvertFrom-Json
    $ProjectRoot = $settings.root
}
if ($ProjectRoot -notmatch '^[A-Za-z]:[\\/]') { throw '请使用本机绝对路径。' }
$root = [IO.Path]::GetFullPath($ProjectRoot)
$launcher = Join-Path $root 'scripts\xintel.ps1'
foreach ($entry in @($root,"$root\scripts",$launcher,"$root\scripts\entry.py",
                      "$root\config\sources.yaml","$root\config\runtime.yaml","$state\manifest.json")) {
    Assert-TrustedPath $entry
}
$digest = (Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash
if ($Action -eq 'Connect') {
    $json = @{root=$root; launcher_sha256=$digest} | ConvertTo-Json -Compress
    $stream = [IO.File]::Open($binding,'CreateNew','Write','None')
    try { $stream.Write([Text.Encoding]::UTF8.GetBytes($json)) } finally { $stream.Dispose() }
} elseif ($digest -ne $settings.launcher_sha256) {
    throw '项目启动器已改变，请复核来源后再重新绑定。'
}
if ($Action -in 'Connect','Locate') {
    [pscustomobject]@{connected=$true;root=$root} | ConvertTo-Json -Compress
    return
}
# Only forward explicitly mapped arguments. No arbitrary command, URL or recipient.
$command = switch ($Action) {
    Check         { 'check' }
    Status        { 'status' }
    Preview       {
        'pipeline'; '--no-push'
        if ($MaxAccounts) { '--max-accounts'; [string]$MaxAccounts }
    }
    Send          { 'pipeline' }
    Resume        {
        if (-not $Date) { throw '续发需要原简报日期。' }
        'pipeline'; '--brief-date'; $Date; '--resume'
        if ($Receipt) { '--confirm'; $Receipt }
    }
    Feedback      {
        if (-not ($Date -and $Item -and $Rating)) { throw '需要日期、条目编号和评价。' }
        'feedback'; 'add'; '--brief'; $Date; '--item'; $Item; '--rating'; $Rating
    }
    FeedbackStats { 'feedback'; 'stats' }
    WeeklyPreview { 'weekly_tune'; '--dry-run' }
    Weekly        { 'weekly_tune' }
    default       { throw '未知操作。' }
}
$command = @($command)
& $launcher @command
exit $LASTEXITCODE
