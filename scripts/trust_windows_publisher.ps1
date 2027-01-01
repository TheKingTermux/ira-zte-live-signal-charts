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
if ($sig.Status -notin @('Valid','NotTrusted')) {
    throw "Signature verification failed: $($sig.Status) $($sig.StatusMessage)"
}
if ($PSCmdlet.ShouldProcess($actual, 'Trust this code-signing certificate for current Windows user')) {
    $cert = $sig.SignerCertificate
    if ($cert.Subject -ne $cert.Issuer) {
        throw 'The signer certificate is not self-signed. Do not promote a leaf certificate to a root; install and verify its issuing CA through your organization trust process instead.'
    }
    $root = Get-ChildItem Cert:\CurrentUser\Root
    $publishers = Get-ChildItem Cert:\CurrentUser\TrustedPublisher
    if (-not ($root | Where-Object Thumbprint -eq $actual)) {
        $temp = Join-Path $env:TEMP "ira-publisher-$actual.cer"
        Export-Certificate -Cert $cert -FilePath $temp -Force | Out-Null
        Import-Certificate -FilePath $temp -CertStoreLocation Cert:\CurrentUser\Root | Out-Null
    }
    if (-not ($publishers | Where-Object Thumbprint -eq $actual)) {
        $temp = Join-Path $env:TEMP "ira-publisher-$actual.cer"
        Export-Certificate -Cert $cert -FilePath $temp -Force | Out-Null
        Import-Certificate -FilePath $temp -CertStoreLocation Cert:\CurrentUser\TrustedPublisher | Out-Null
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    }
    $after = Get-AuthenticodeSignature -LiteralPath $File
    if ($after.Status -ne "Valid") { throw "Certificate was installed, but Windows still does not trust the file: $($after.Status)" }
    Write-Host "Trusted publisher installed for current user: $actual"
    Write-Host 'This does not establish public CA reputation or SmartScreen reputation.'
}
