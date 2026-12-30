$ErrorActionPreference='Stop'
$base=$PSScriptRoot
$pathFile=Join-Path $base 'local\python-path.txt'
if(!(Test-Path -LiteralPath $pathFile)){throw 'Install the new version first.'}
$exe=[IO.File]::ReadAllText($pathFile).Trim()
if(!(Test-Path -LiteralPath $exe -PathType Leaf)){throw 'Repair the installation first.'}
& $exe -B -X utf8 (Join-Path $base 'tools\dsh_acceptance.py')
if($LASTEXITCODE -ne 0){throw 'Storage acceptance failed. Do not post private values.'}
