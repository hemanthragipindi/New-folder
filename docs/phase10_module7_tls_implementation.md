# HEVIKA AI — Phase 10 Module 7: LAN TLS Implementation Report

## Architecture

HEVIKA AI secures local area network (LAN) communication between Windows desktop and mobile companions using local sovereign TLS certificates combined with pairing-ceremony certificate pinning.

---

## 1. Zero-Dependency X.509 Certificate Generation
- **Service**: [LanTlsService](file:///A:/New%20folder/backend/app/services/lan_tls_service.py)
- **Key Strategy**: 2048-bit RSA key pair generated natively on Windows via .NET Cryptography (`RSACryptoServiceProvider` / `CertificateRequest`) without requiring third-party pip cryptography dependencies or internet access.
- **Subject Alternative Names (SAN)**:
  - `localhost`
  - `127.0.0.1`
  - `hevika.local`
  - Primary active LAN IPv4 interface
- **Certificate Lifetime**: 2 years from generation.
- **Persistence**:
  - `backend/data/certs/hevika_lan_cert.pem` (X.509 Certificate)
  - `backend/data/certs/hevika_lan_key.pem` (PKCS#1 Private Key)
  - `backend/data/certs/hevika_lan_thumbprint.txt` (SHA-256 Fingerprint)

---

## 2. Pairing Ceremony Certificate Pinning
1. When the desktop user starts pairing (`POST /api/v1/pairing/start`):
   - `LanTlsService.get_certificate_fingerprint()` computes the SHA-256 hash formatted as colon-separated hex bytes.
   - Deep-link payload embeds `&fp=<FINGERPRINT>`.
   - When LAN companion access is enabled, server URLs are published with `https://`.
2. When Android scans the QR code:
   - Stores `serverFingerprint` in secure storage state.
   - Pinned fingerprint is enforced for all subsequent HTTPS API connections.
   - Fingerprint mismatches immediately raise `CertificateMismatchError` and abort request.

---

## 3. Server-Side LAN Transport Security Enforcement
- In [app/core/security.py](file:///A:/New%20folder/backend/app/core/security.py) `get_authenticated_device()`:
  - Loopback calls (`127.0.0.1`, `localhost`) remain permitted over HTTP for developer and desktop operations.
  - Remote callers over LAN are checked: if `request.url.scheme != 'https'` and `x-forwarded-proto != 'https'`, request is rejected with `HTTP 403 Forbidden` (`HVK-NET-002`).
