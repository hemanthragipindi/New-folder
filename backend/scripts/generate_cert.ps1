param(
    [string]$CertDir = "A:\New folder\backend\data\certs"
)

if (-not (Test-Path $CertDir)) {
    New-Item -ItemType Directory -Path $CertDir -Force | Out-Null
}

$certFile = Join-Path $CertDir "hevika_lan_cert.pem"
$keyFile = Join-Path $CertDir "hevika_lan_key.pem"
$thumbFile = Join-Path $CertDir "hevika_lan_thumbprint.txt"

function Encode-DerInteger([byte[]]$data) {
    if (($data[0] -band 0x80) -ne 0) {
        $data = [byte[]](,0x00 + $data)
    }
    $len = $data.Length
    if ($len -lt 128) {
        $lenBytes = [byte[]]@($len)
    } else {
        $lenVal = $len
        $lb = New-Object System.Collections.Generic.List[byte]
        while ($lenVal -gt 0) {
            $lb.Insert(0, [byte]($lenVal -band 0xFF))
            $lenVal = $lenVal -shr 8
        }
        $lb.Insert(0, [byte](0x80 -bor $lb.Count))
        $lenBytes = $lb.ToArray()
    }
    return [byte[]](@([byte]0x02) + $lenBytes + $data)
}

function Encode-DerSequence([byte[]]$data) {
    $len = $data.Length
    if ($len -lt 128) {
        $lenBytes = [byte[]]@($len)
    } else {
        $lenVal = $len
        $lb = New-Object System.Collections.Generic.List[byte]
        while ($lenVal -gt 0) {
            $lb.Insert(0, [byte]($lenVal -band 0xFF))
            $lenVal = $lenVal -shr 8
        }
        $lb.Insert(0, [byte](0x80 -bor $lb.Count))
        $lenBytes = $lb.ToArray()
    }
    return [byte[]](@([byte]0x30) + $lenBytes + $data)
}

$rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider(2048)

$req = New-Object System.Security.Cryptography.X509Certificates.CertificateRequest(
    "CN=HEVIKA-DESKTOP",
    $rsa,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256,
    [System.Security.Cryptography.RSASignaturePadding]::Pkcs1
)

$sanBuilder = New-Object System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder
$sanBuilder.AddDnsName("localhost")
$sanBuilder.AddDnsName("hevika.local")
$sanBuilder.AddIpAddress([System.Net.IPAddress]::Parse("127.0.0.1"))
$req.CertificateExtensions.Add($sanBuilder.Build())

$notBefore = [DateTimeOffset]::UtcNow.AddDays(-1)
$notAfter = [DateTimeOffset]::UtcNow.AddYears(2)
$cert = $req.CreateSelfSigned($notBefore, $notAfter)

# Export Certificate
$certBytes = $cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert)
$certBase64 = [Convert]::ToBase64String($certBytes, [Base64FormattingOptions]::InsertLineBreaks)
$certPem = "-----BEGIN CERTIFICATE-----`n" + $certBase64 + "`n-----END CERTIFICATE-----`n"
[IO.File]::WriteAllText($certFile, $certPem, [Text.Encoding]::ASCII)

# Export Private Key PKCS#1
$params = $rsa.ExportParameters($true)
$seq = New-Object System.Collections.Generic.List[byte]
# Version 0 (single byte 0x00)
$seq.AddRange((Encode-DerInteger (New-Object byte[](1))))
$seq.AddRange((Encode-DerInteger $params.Modulus))
$seq.AddRange((Encode-DerInteger $params.Exponent))
$seq.AddRange((Encode-DerInteger $params.D))
$seq.AddRange((Encode-DerInteger $params.P))
$seq.AddRange((Encode-DerInteger $params.Q))
$seq.AddRange((Encode-DerInteger $params.DP))
$seq.AddRange((Encode-DerInteger $params.DQ))
$seq.AddRange((Encode-DerInteger $params.InverseQ))

$derBytes = Encode-DerSequence ($seq.ToArray())
$keyBase64 = [Convert]::ToBase64String($derBytes, [Base64FormattingOptions]::InsertLineBreaks)
$keyPem = "-----BEGIN RSA PRIVATE KEY-----`n" + $keyBase64 + "`n-----END RSA PRIVATE KEY-----`n"
[IO.File]::WriteAllText($keyFile, $keyPem, [Text.Encoding]::ASCII)

# Compute SHA-256 Fingerprint
$hasher = [System.Security.Cryptography.SHA256]::Create()
$hashBytes = $hasher.ComputeHash($certBytes)
$fingerprint = ($hashBytes | ForEach-Object { $_.ToString("X2") }) -join ":"
[IO.File]::WriteAllText($thumbFile, $fingerprint, [Text.Encoding]::ASCII)

Write-Output "SUCCESS:$fingerprint"
