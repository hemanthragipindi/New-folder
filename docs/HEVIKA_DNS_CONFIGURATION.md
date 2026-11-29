# HEVIKA AI — Cloudflare DNS Configuration

## Domain: `hevikafunds.in`

> [!IMPORTANT]
> **STRICT DEPLOYMENT AUTHORIZATION NOTICE**
> Do not execute or commit changes to live Cloudflare DNS until the proposed records below have been reviewed and explicitly approved by the user.

---

## 1. Proposed DNS Records for Cloudflare

| Record Type | Name / Host | Target / Content | Proxy Status | TTL | Purpose |
|---|---|---|---|---|---|
| **CNAME** | `@` (root) | `hevika-frontend.onrender.com` | **Proxied (Orange Cloud)** | Auto | Routes `https://hevikafunds.in` to the React + Vite frontend landing page on Render. |
| **CNAME** | `www` | `hevikafunds.in` (or `hevika-frontend.onrender.com`) | **Proxied (Orange Cloud)** | Auto | Routes `https://www.hevikafunds.in` to the frontend. |
| **CNAME** | `api` | `hevika-backend.onrender.com` | **Proxied (Orange Cloud)** | Auto | Routes `https://api.hevikafunds.in` to the FastAPI backend on Render. |

*(Note: If Render assigns custom domain validation CNAME records, e.g. for SSL verification, those will be added in addition to the routing CNAMEs above).*

---

## 2. Records That Must Be Preserved (Never Overwrite or Delete)

The following existing DNS records must remain completely intact:
- **MX Records**: All email exchange records (e.g., Google Workspace, Zoho Mail, Microsoft 365, or host webmail).
- **TXT Records**:
  - SPF records (`v=spf1 ...`)
  - DKIM records (`google._domainkey`, `k1._domainkey`, etc.)
  - DMARC records (`_dmarc.hevikafunds.in`)
  - Domain ownership verification tokens (Google Search Console, Microsoft, etc.)

---

## 3. Cloudflare SSL/TLS & Edge Security Settings

To ensure zero-configuration, military-grade end-to-end security:

1. **SSL/TLS Encryption Mode**:
   - Set to **Full (Strict)**.
   - Cloudflare verifies the validity of the SSL certificate provided by Render, preventing man-in-the-middle attacks between Cloudflare and origin.
2. **Always Use HTTPS**:
   - **Enabled** (Cloudflare automatically redirects all plaintext `http://` traffic to secure `https://` with HTTP 301).
3. **Automatic HTTPS Rewrites**:
   - **Enabled** (Rewrites any insecure mixed-content links to HTTPS automatically).
4. **Minimum TLS Version**:
   - Set to **TLS 1.2** or **TLS 1.3**. Deprecate TLS 1.0 and 1.1.
5. **HTTP Strict Transport Security (HSTS)**:
   - Max Age: `6 months` (`15768000` seconds).
   - Include Subdomains: `Enabled`.
   - Preload: `Optional` (recommended for production).
6. **WebSockets Support**:
   - **Enabled** (Under Network tab, ensuring real-time Server-Sent Events (SSE) and sync streaming pass without interruption).

---

## 4. Redirect Rules (Cloudflare Page Rules / Redirect Rules)

Configure a URL Redirect Rule in Cloudflare to normalize traffic to the primary domain:

- **Source URL**: `http://www.hevikafunds.in/*` and `https://www.hevikafunds.in/*`
- **Destination URL**: `https://hevikafunds.in/$1`
- **Status Code**: `301 - Permanent Redirect`

---

## 5. DNS Verification Commands

Once approved and applied, test resolution from the terminal:

```powershell
# Verify root domain resolves to Cloudflare edge IPs
Resolve-DnsName -Name "hevikafunds.in" -Type A

# Verify API subdomain resolves
Resolve-DnsName -Name "api.hevikafunds.in" -Type CNAME

# Verify HTTPS certificate handshake
curl -I -s "https://api.hevikafunds.in/health"
```
