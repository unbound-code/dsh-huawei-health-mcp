param([Parameter(Mandatory=$true)][string]$Harness)
$ErrorActionPreference='Stop'
$app=(Resolve-Path -LiteralPath $Harness).Path
if([IO.Path]::GetFileName($app) -ne 'DeepSeek Harness.exe'){throw 'Select the installed DeepSeek Harness.exe'}
$keys='HTC_AUTHORIZATION','HTC_CLIENT_ID'
$prior=@{}
try {
  foreach($key in $keys){
    $prior[$key]=[Environment]::GetEnvironmentVariable($key,'Process')
    $sec=Read-Host -Prompt $key -AsSecureString
    if($sec.Length -eq 0){throw 'Missing value'}
    $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try {[Environment]::SetEnvironmentVariable($key,[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr),'Process')}
    finally {[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr);$sec.Dispose()}
  }
  Start-Process -FilePath $app
} finally {
  foreach($key in $prior.Keys){[Environment]::SetEnvironmentVariable($key,$prior[$key],'Process')}
}
