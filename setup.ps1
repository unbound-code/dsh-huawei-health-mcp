param([string]$Python)
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$up=Join-Path $PSScriptRoot 'upstream'
$local=Join-Path $up '.venv\Scripts\python.exe'
$old=Join-Path $HOME 'Documents\deepseek-harness\default-workspace\huawei-health-mcp\upstream\.venv\Scripts\python.exe'
if(!$Python){
  if(Test-Path -LiteralPath $local){$Python=$local}
  elseif(Test-Path -LiteralPath $old){$Python=$old}
  else{
    if(Get-Command py -ErrorAction SilentlyContinue){& py -3 -m venv (Join-Path $up '.venv')}
    else{& python -m venv (Join-Path $up '.venv')}
    if($LASTEXITCODE){throw 'Install Python 3.12+ first'}
    & $local -m pip install -r (Join-Path $up 'requirements.txt')
    if($LASTEXITCODE){throw 'Dependency setup failed'}
    $Python=$local
  }
}
$Python=(Resolve-Path -LiteralPath $Python).Path
& $Python -B (Join-Path $PSScriptRoot 'tools\verify_mcp.py') --python $Python --cwd $up
if($LASTEXITCODE){throw 'MCP verification failed. Check dependencies.'}
$check=Join-Path $PSScriptRoot 'tests\huawei_offline.py'
if(Test-Path -LiteralPath $check){
    & $Python -B $check
    if($LASTEXITCODE){throw 'Connector contract tests failed'}
}
$build=Join-Path $PSScriptRoot 'local\dsh-huawei-health-mcp'
[IO.Directory]::CreateDirectory($build) | Out-Null
Copy-Item -Path (Join-Path $PSScriptRoot 'bundle\*') -Destination $build -Recurse -Force
$patch=Join-Path $build 'cordis.patch.yml'
$template=[IO.File]::ReadAllText((Join-Path $PSScriptRoot 'tools\patch.template.yml'))
$content=$template.Replace('PYTHON_PATH',$Python.Replace("'","''")).Replace('UPSTREAM_DIR',$up.Replace("'","''"))
[IO.File]::WriteAllText($patch,$content,[Text.UTF8Encoding]::new($false))
Write-Host "Python: $Python"
Write-Host "Install bundle: $(Split-Path $patch)"
