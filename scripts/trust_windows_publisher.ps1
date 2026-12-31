[CmdletBinding(SupportsShouldProcess=$true, ConfirmImpact='High')]
param(
    [Parameter(Mandatory=$true)][string]$File,
    [Parameter(Mandatory=$true)][string]$ExpectedThumbprint,
    [switch]$AcceptTrust
)
$ErrorActionPreference = 'Stop'
if (-not $AcceptTrust) {
    throw 'Trust is an explicit security decision. Review the certificate fingerprint out-of-band, then rerun with -AcceptTrust.'
}
if (-not (Test-Path -LiteralPath $File)) { throw "File not found: $File" }
$sig = Get-AuthenticodeSignature -LiteralPath $File
if (-not $sig.SignerCertificate) { throw 'The file has no Authenticode signer certificate.' }
$actual = ($sig.SignerCertificate.Thumbprint -replace '\s','').ToUpperInvariant()
$expected = ($ExpectedThumbprint -replace '\s','').ToUpperInvariant()
if ($actual -ne $expected) { throw "Signer thumbprint mismatch. Actual: $actual" }
if ($sig.Status -notin @('Valid','UnknownError','NotTrusted')) {
    throw "Signature verification failed: $($sig.Status) $($sig.StatusMessage)"
}
if ($PSCmdlet.ShouldProcess($actual, 'Trust this code-signing certificate for current Windows user')) {
    $cert = $sig.SignerCertificate
    $root = Get-Item Cert:\CurrentUser\Root
    $publishers = Get-Item Cert:\CurrentUser\TrustedPublisher
    if (-not ($root.GetChildItem() | Where-Object Thumbprint -eq $actual)) {
        Import-Certificate -FilePath (Export-Certificate -Cert $cert -FilePath (Join-Path $env:TEMP "ira-publisher-$actual.cer") -Force).FullName -CertStoreLocation Cert:\CurrentUser\Root | Out-Null
    }
    if (-not ($publishers.GetChildItem() | Where-Object Thumbprint -eq $actual)) {
        $temp = Join-Path $env:TEMP "ira-publisher-$actual.cer"
        Export-Certificate -Cert $cert -FilePath $temp -Force | Out-Null
        Import-Certificate -FilePath $temp -CertStoreLocation Cert:\CurrentUser\TrustedPublisher | Out-Null
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Trusted publisher installed for current user: $actual"
    Write-Host 'This does not establish public CA reputation or SmartScreen reputation.'
}
