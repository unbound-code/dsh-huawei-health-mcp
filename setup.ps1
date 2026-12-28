param([string]$Python,[switch]$LegacyEnv,[switch]$Repair,[switch]$Check)
$ErrorActionPreference='Stop'
$task=if($Check){'check'}elseif($Repair){'repair'}else{'install'}
$program=Join-Path $PSScriptRoot 'tools\installer.py'
$opts=@('-I','-B','-X','utf8',$program,$task)
if($LegacyEnv){ $opts+='--legacy' }
if($Python){
    $exe=(Resolve-Path -LiteralPath $Python).Path
    $opts+=@('--python',$exe)
    & $exe @opts
} elseif (!$LegacyEnv) {
    & (Join-Path $PSScriptRoot 'launch.cmd') $task
} elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py.exe -3 @opts
} else { & python.exe @opts }
if($LASTEXITCODE -ne 0){throw '安装或检查未完成。请查看上方错误分类和本地安装日志。'}
