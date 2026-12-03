"""Server-authoritative 48-hour mandatory update policy engine for HEVIKA AI."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.core.logging import get_logger
from app.db.database import get_connection

logger = get_logger("hevika.services.update_policy")

MANIFEST_PATH = Path(__file__).resolve().parent.parent / "core" / "release_manifest.json"
DEFAULT_GRACE_HOURS = 48
REMINDER_THRESHOLD_HOURS = 24
ANDROID_DEBUG_CERT_SHA256 = "FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C"
PRODUCTION_ANDROID_CERT_SHA256 = "1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9"
SHA256_HEX_RE = re.compile(r"^[0-9A-F]{64}$")
VERSION_STR_RE = re.compile(r"^v?\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9.-]+)?$")


def validate_release_version(value: str, field_name: str = "version") -> str:
    """Validate semantic release version strings (e.g. '0.5.0', 'v1.0.2')."""
    cleaned = (value or "").strip()
    if not cleaned or not VERSION_STR_RE.match(cleaned):
        raise ValueError(f"Invalid {field_name}: '{value}'. Expected numeric semantic version (e.g. '0.5.0').")
    return cleaned


def normalize_signature_thumbprint(value: Optional[str]) -> str:
    """Normalize certificate thumbprints/SHA-256 fingerprints by stripping colons and uppercasing."""
    return (value or "").replace(":", "").strip().upper()


def is_valid_sha256_hex(value: Optional[str]) -> bool:
    """Return True if value is a valid 64-character hex SHA-256 digest."""
    return bool(SHA256_HEX_RE.match((value or "").strip().upper()))


def validate_https_release_url(url: Optional[str]) -> Optional[str]:
    """Ensure release URLs use HTTPS with a valid hostname and no embedded credentials."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("Release URLs must use https:// with a valid hostname and no embedded credentials.")
    return cleaned


def is_release_updater_eligible(platform_name: str, policy: Dict[str, Any]) -> bool:
    """Return True only when binary integrity, cryptographic signing, and publisher identity rules pass."""
    if policy.get("distribution_channel") == "play_store" and bool(policy.get("play_store_url")):
        return True
    dl = (policy.get("download_url") or "").strip().lower()
    has_verified_download = bool(
        policy.get("verified")
        and dl.startswith("https://")
        and is_valid_sha256_hex(policy.get("sha256"))
        and int(policy.get("size_bytes") or 0) > 0
    )
    if not has_verified_download or not bool(policy.get("signed")):
        return False
    if platform_name == "android":
        thumb = normalize_signature_thumbprint(policy.get("signature_thumbprint"))
        if not thumb or thumb == ANDROID_DEBUG_CERT_SHA256 or thumb != PRODUCTION_ANDROID_CERT_SHA256:
            return False
    return True


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parse semantic version string (e.g. '0.4.0' or 'v0.5.1') into an integer tuple."""
    cleaned = (version_str or "0.0.0").strip().lstrip("vV").split("-")[0].split("+")[0]
    parts: List[int] = []
    for seg in cleaned.split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            digits = "".join(ch for ch in seg if ch.isdigit())
            parts.append(int(digits) if digits else 0)
    return tuple(parts or [0])


def parse_utc_iso(value: Optional[str], fallback: Optional[datetime] = None) -> datetime:
    """Parse ISO-8601 timestamp into timezone-aware UTC datetime."""
    if not value:
        return fallback or datetime.now(timezone.utc)
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_static_manifest() -> Dict[str, Any]:
    """Load fallback static release manifest bundled with backend."""
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception as err:
            logger.warning(f"Could not parse release_manifest.json: {err}")
    return {
        "product": "HEVIKA AI",
        "portal_url": "https://ai.hevikafunds.in",
        "api_url": "https://hevika-ai.onrender.com",
        "updated_at": "2026-12-01T00:00:00Z",
        "windows": {
            "version": "0.4.0",
            "minimum_supported_version": "0.4.0",
            "release_published_at": "2026-12-01T00:00:00Z",
            "mandatory_after": "2026-12-03T00:00:00Z",
            "critical_security_update": False,
            "withdrawn": False,
            "filename": "HEVIKA AI_0.4.0_x64-setup.exe",
            "size_bytes": 0,
            "sha256": None,
            "download_url": None,
            "verified": False,
            "signed": False,
            "release_notes": [
                "Cloud-powered Groq AI (openai/gpt-oss-120b + backup 20b) via https://hevika-ai.onrender.com",
                "Bundled local Windows agent with invisible lifecycle management",
                "Siri-style floating voice orb and configurable openWakeWord listener",
            ],
        },
        "android": {
            "version": "0.5.0",
            "minimum_supported_version": "0.5.0",
            "release_published_at": "2026-12-01T00:00:00Z",
            "mandatory_after": "2026-12-03T00:00:00Z",
            "critical_security_update": False,
            "withdrawn": False,
            "filename": "hevika-ai-companion-v0.5.0-release.apk",
            "size_bytes": 0,
            "sha256": None,
            "download_url": None,
            "verified": False,
            "signed": True,
            "release_notes": [
                "Direct HTTPS connectivity to hevika-ai.onrender.com",
                "Android Keystore-backed SecureStore credential protection",
                "Cloud chat, workflow approvals, and device pairing",
            ],
        },
    }


class UpdatePolicyService:
    """Manages platform release policies, 48-hour grace periods, and server-side evaluation."""

    @classmethod
    def _row_to_policy(cls, platform: str, row: Any) -> Dict[str, Any]:
        notes = []
        try:
            notes = json.loads(row["release_notes_json"] or "[]")
        except Exception:
            notes = []

        try:
            ver_code = int(row["version_code"]) if row["version_code"] is not None else 1
        except (KeyError, IndexError, TypeError, ValueError):
            ver_code = 1

        return {
            "platform": platform,
            "version": row["latest_version"],
            "latest_version": row["latest_version"],
            "version_code": ver_code,
            "minimum_supported_version": row["minimum_supported_version"],
            "release_published_at": row["release_published_at"],
            "mandatory_after": row["mandatory_after"],
            "critical_security_update": bool(row["critical_security_update"]),
            "withdrawn": bool(row["withdrawn"]),
            "withdrawn_reason": row["withdrawn_reason"],
            "filename": row["filename"],
            "size_bytes": int(row["size_bytes"] or 0),
            "sha256": row["sha256"],
            "download_url": row["download_url"],
            "signature_thumbprint": row["signature_thumbprint"],
            "play_store_url": row["play_store_url"],
            "distribution_channel": row["distribution_channel"] or "direct",
            "verified": bool(row["verified"]),
            "signed": bool(row["signed"]),
            "release_notes": notes,
            "updated_at": row["updated_at"],
            "updated_by": row["updated_by"],
        }

    @classmethod
    def get_platform_policy(cls, platform: str) -> Dict[str, Any]:
        """Fetch active server release policy for a platform from DB or seed from manifest."""
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM release_policies WHERE platform = ?",
                (platform,),
            ).fetchone()
            if row:
                return cls._row_to_policy(platform, row)
        except Exception as err:
            logger.debug(f"release_policies lookup fallback for {platform}: {err}")
        finally:
            conn.close()

        manifest = load_static_manifest()
        entry = manifest.get(platform, {})
        ver = entry.get("version", "0.4.0" if platform == "windows" else "0.5.0")
        pub_at = entry.get("release_published_at") or manifest.get("updated_at") or "2026-12-01T00:00:00Z"
        pub_dt = parse_utc_iso(pub_at)
        crit = bool(entry.get("critical_security_update", False))
        mand_after = entry.get("mandatory_after") or (
            pub_dt if crit else pub_dt + timedelta(hours=DEFAULT_GRACE_HOURS)
        ).isoformat()

        return {
            "platform": platform,
            "version": ver,
            "latest_version": ver,
            "version_code": int(entry.get("version_code") or 1),
            "minimum_supported_version": entry.get("minimum_supported_version", ver),
            "release_published_at": pub_dt.isoformat(),
            "mandatory_after": mand_after,
            "critical_security_update": crit,
            "withdrawn": bool(entry.get("withdrawn", False)),
            "withdrawn_reason": entry.get("withdrawn_reason"),
            "filename": entry.get("filename"),
            "size_bytes": int(entry.get("size_bytes") or 0),
            "sha256": entry.get("sha256"),
            "download_url": entry.get("download_url"),
            "signature_thumbprint": entry.get("signature_thumbprint"),
            "play_store_url": entry.get("play_store_url"),
            "distribution_channel": entry.get("distribution_channel", "direct"),
            "verified": bool(entry.get("verified", False)),
            "signed": bool(entry.get("signed", platform == "android")),
            "release_notes": entry.get("release_notes", []),
            "min_os": entry.get("min_os"),
            "updated_at": manifest.get("updated_at") or pub_dt.isoformat(),
            "updated_by": "system_manifest",
        }

    @classmethod
    def get_full_manifest(cls) -> Dict[str, Any]:
        """Build combined official manifest backed by active server policy rows."""
        base = load_static_manifest()
        win = cls.get_platform_policy("windows")
        and_p = cls.get_platform_policy("android")

        def _public_block(platform_name: str, p: Dict[str, Any], orig: Dict[str, Any]) -> Dict[str, Any]:
            is_verified = bool(p["verified"])
            is_signed = bool(p["signed"])
            updater_ok = is_release_updater_eligible(platform_name, p)
            merged = dict(orig)
            merged.update({
                "version": p["latest_version"],
                "latest_version": p["latest_version"],
                "version_code": int(p.get("version_code") or 1),
                "minimum_supported_version": p["minimum_supported_version"],
                "release_published_at": p["release_published_at"],
                "mandatory_after": p["mandatory_after"],
                "critical_security_update": p["critical_security_update"],
                "withdrawn": p["withdrawn"],
                "withdrawn_reason": p["withdrawn_reason"],
                "filename": p["filename"],
                "size_bytes": p["size_bytes"],
                "sha256": p["sha256"],
                "download_url": p["download_url"] if is_verified else None,
                "signature_thumbprint": p["signature_thumbprint"],
                "play_store_url": p["play_store_url"],
                "distribution_channel": p["distribution_channel"],
                "verified": is_verified,
                "signed": is_signed,
                "updater_eligible": updater_ok,
                "release_notes": p["release_notes"],
            })
            return merged

        return {
            "product": base.get("product", "HEVIKA AI"),
            "portal_url": base.get("portal_url", "https://ai.hevikafunds.in"),
            "api_url": base.get("api_url", "https://hevika-ai.onrender.com"),
            "updated_at": max(win.get("updated_at", ""), and_p.get("updated_at", "")) or base.get("updated_at"),
            "windows": _public_block("windows", win, base.get("windows", {})),
            "android": _public_block("android", and_p, base.get("android", {})),
        }

    @classmethod
    def publish_release(
        cls,
        *,
        platform: str,
        latest_version: str,
        version_code: int = 1,
        minimum_supported_version: Optional[str] = None,
        grace_period_hours: float = 48.0,
        critical_security_update: bool = False,
        release_published_at: Optional[str] = None,
        mandatory_after: Optional[str] = None,
        filename: Optional[str] = None,
        size_bytes: int = 0,
        sha256: Optional[str] = None,
        download_url: Optional[str] = None,
        signature_thumbprint: Optional[str] = None,
        play_store_url: Optional[str] = None,
        distribution_channel: str = "direct",
        verified: bool = False,
        signed: bool = False,
        release_notes: Optional[List[str]] = None,
        updated_by: str = "admin",
        allow_replace_withdrawn: bool = True,
    ) -> Dict[str, Any]:
        """Publish or replace a platform release with strict metadata, HTTPS, hash, and cert validation."""
        if platform not in ("windows", "android"):
            raise ValueError("Unsupported release platform.")
        latest_version = validate_release_version(latest_version, "latest_version")
        if minimum_supported_version is not None:
            minimum_supported_version = validate_release_version(
                minimum_supported_version, "minimum_supported_version"
            )
        normalized_ver_code = int(version_code or 1)
        if normalized_ver_code < 1:
            raise ValueError("version_code must be >= 1.")

        clean_download_url = validate_https_release_url(download_url)
        clean_play_url = validate_https_release_url(play_store_url)
        clean_sha256 = sha256.strip().upper() if sha256 and sha256.strip() else None
        if clean_sha256 is not None and not is_valid_sha256_hex(clean_sha256):
            raise ValueError("Invalid SHA-256 checksum: expected exactly 64 hexadecimal characters.")
        clean_thumb = normalize_signature_thumbprint(signature_thumbprint) or None
        if clean_thumb is not None and not is_valid_sha256_hex(clean_thumb):
            raise ValueError("Invalid signature_thumbprint: expected a 64-character hex SHA-256 fingerprint.")

        has_direct_asset = bool(distribution_channel == "direct" and (verified or clean_download_url))
        if has_direct_asset:
            if not clean_download_url:
                raise ValueError("Verified direct releases require an HTTPS download_url.")
            if not clean_sha256:
                raise ValueError("Verified direct releases require a valid 64-character SHA-256 checksum.")
            if int(size_bytes or 0) <= 0:
                raise ValueError("Verified direct releases require a positive file size_bytes.")

        if platform == "android" and distribution_channel == "direct" and (verified or clean_download_url or signed or clean_thumb):
            if not signed:
                raise ValueError("Android website releases must be production-signed (signed=true).")
            if not clean_thumb:
                raise ValueError("Android releases require the production signing certificate SHA-256 fingerprint.")
            if clean_thumb == ANDROID_DEBUG_CERT_SHA256:
                raise ValueError("Debug-signed Android APKs (CN=Android Debug) are rejected for website release.")
            if clean_thumb != PRODUCTION_ANDROID_CERT_SHA256:
                raise ValueError("Android certificate SHA-256 fingerprint does not match the pinned production identity.")

        existing = cls.get_platform_policy(platform)

        # Prevent silent accidental version/versionCode downgrade unless replacing an explicitly withdrawn release
        existing_tuple = (parse_version(existing["latest_version"]), int(existing.get("version_code") or 1))
        incoming_tuple = (parse_version(latest_version), normalized_ver_code)
        if (
            incoming_tuple < existing_tuple
            and not (allow_replace_withdrawn and existing.get("withdrawn"))
        ):
            raise ValueError(
                f"Version downgrade rejected: '{latest_version}' (code {normalized_ver_code}) is older than current "
                f"'{existing['latest_version']}' (code {existing_tuple[1]}). Withdraw the defective release first if replacing."
            )

        now_utc = datetime.now(timezone.utc)
        pub_dt = parse_utc_iso(release_published_at, fallback=now_utc)

        if critical_security_update:
            mand_dt = pub_dt
        elif mandatory_after:
            mand_dt = parse_utc_iso(mandatory_after)
        else:
            effective_hours = max(0.0, float(grace_period_hours))
            mand_dt = pub_dt + timedelta(hours=effective_hours)

        min_ver = minimum_supported_version or existing.get("minimum_supported_version") or latest_version
        if parse_version(min_ver) > parse_version(latest_version):
            min_ver = latest_version

        notes_json = json.dumps(release_notes if release_notes is not None else existing.get("release_notes", []))
        now_iso = now_utc.isoformat()

        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO release_policies (
                    platform, latest_version, version_code, minimum_supported_version, release_published_at,
                    mandatory_after, critical_security_update, withdrawn, withdrawn_reason,
                    filename, size_bytes, sha256, download_url, signature_thumbprint,
                    play_store_url, distribution_channel, verified, signed,
                    release_notes_json, updated_at, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (platform) DO UPDATE SET
                    latest_version = excluded.latest_version,
                    version_code = excluded.version_code,
                    minimum_supported_version = excluded.minimum_supported_version,
                    release_published_at = excluded.release_published_at,
                    mandatory_after = excluded.mandatory_after,
                    critical_security_update = excluded.critical_security_update,
                    withdrawn = 0,
                    withdrawn_reason = NULL,
                    filename = excluded.filename,
                    size_bytes = excluded.size_bytes,
                    sha256 = excluded.sha256,
                    download_url = excluded.download_url,
                    signature_thumbprint = excluded.signature_thumbprint,
                    play_store_url = excluded.play_store_url,
                    distribution_channel = excluded.distribution_channel,
                    verified = excluded.verified,
                    signed = excluded.signed,
                    release_notes_json = excluded.release_notes_json,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    platform,
                    latest_version.strip(),
                    normalized_ver_code,
                    min_ver.strip(),
                    pub_dt.isoformat(),
                    mand_dt.isoformat(),
                    1 if critical_security_update else 0,
                    filename if filename is not None else existing.get("filename"),
                    int(size_bytes),
                    clean_sha256,
                    clean_download_url,
                    clean_thumb,
                    clean_play_url,
                    distribution_channel,
                    1 if verified else 0,
                    1 if signed else 0,
                    notes_json,
                    now_iso,
                    updated_by,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        logger.info(
            f"Admin '{updated_by}' published {platform} release v{latest_version} "
            f"(min={min_ver}, critical={critical_security_update}, mandatory_after={mand_dt.isoformat()})"
        )
        return cls.get_platform_policy(platform)

    @classmethod
    def withdraw_release(
        cls,
        *,
        platform: str,
        reason: str = "Withdrawn by administrator due to release defect.",
        updated_by: str = "admin",
    ) -> Dict[str, Any]:
        """Withdraw an active or defective release so clients do not install it."""
        current = cls.get_platform_policy(platform)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO release_policies (
                    platform, latest_version, minimum_supported_version, release_published_at,
                    mandatory_after, critical_security_update, withdrawn, withdrawn_reason,
                    filename, size_bytes, sha256, download_url, signature_thumbprint,
                    play_store_url, distribution_channel, verified, signed,
                    release_notes_json, updated_at, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, NULL, ?, ?, ?, 0, ?, ?, ?, ?)
                ON CONFLICT (platform) DO UPDATE SET
                    withdrawn = 1,
                    withdrawn_reason = excluded.withdrawn_reason,
                    verified = 0,
                    download_url = NULL,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    platform,
                    current["latest_version"],
                    current["minimum_supported_version"],
                    current["release_published_at"],
                    current["mandatory_after"],
                    1 if current["critical_security_update"] else 0,
                    reason,
                    current["filename"],
                    current["size_bytes"],
                    current["sha256"],
                    current["signature_thumbprint"],
                    current["play_store_url"],
                    current["distribution_channel"],
                    1 if current["signed"] else 0,
                    json.dumps(current.get("release_notes", [])),
                    now_iso,
                    updated_by,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        logger.warning(f"Admin '{updated_by}' withdrew {platform} release v{current['latest_version']}: {reason}")
        return cls.get_platform_policy(platform)

    @classmethod
    def update_policy_thresholds(
        cls,
        *,
        platform: str,
        minimum_supported_version: Optional[str] = None,
        grace_period_hours: Optional[float] = None,
        critical_security_update: Optional[bool] = None,
        mandatory_after: Optional[str] = None,
        updated_by: str = "admin",
    ) -> Dict[str, Any]:
        """Update platform minimum_supported_version, grace window, or critical mandatory flag."""
        current = cls.get_platform_policy(platform)
        pub_dt = parse_utc_iso(current["release_published_at"])
        crit = current["critical_security_update"] if critical_security_update is None else bool(critical_security_update)
        min_ver = (
            validate_release_version(minimum_supported_version, "minimum_supported_version")
            if minimum_supported_version is not None
            else current["minimum_supported_version"]
        )
        if parse_version(min_ver) > parse_version(current["latest_version"]):
            raise ValueError(
                f"minimum_supported_version '{min_ver}' cannot exceed latest_version '{current['latest_version']}'."
            )

        if crit:
            mand_dt = pub_dt
        elif mandatory_after:
            mand_dt = parse_utc_iso(mandatory_after)
        elif grace_period_hours is not None:
            mand_dt = pub_dt + timedelta(hours=max(0.0, float(grace_period_hours)))
        else:
            mand_dt = parse_utc_iso(current["mandatory_after"])

        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO release_policies (
                    platform, latest_version, minimum_supported_version, release_published_at,
                    mandatory_after, critical_security_update, withdrawn, withdrawn_reason,
                    filename, size_bytes, sha256, download_url, signature_thumbprint,
                    play_store_url, distribution_channel, verified, signed,
                    release_notes_json, updated_at, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (platform) DO UPDATE SET
                    minimum_supported_version = excluded.minimum_supported_version,
                    mandatory_after = excluded.mandatory_after,
                    critical_security_update = excluded.critical_security_update,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    platform,
                    current["latest_version"],
                    min_ver.strip(),
                    pub_dt.isoformat(),
                    mand_dt.isoformat(),
                    1 if crit else 0,
                    1 if current["withdrawn"] else 0,
                    current["withdrawn_reason"],
                    current["filename"],
                    current["size_bytes"],
                    current["sha256"],
                    current["download_url"],
                    current["signature_thumbprint"],
                    current["play_store_url"],
                    current["distribution_channel"],
                    1 if current["verified"] else 0,
                    1 if current["signed"] else 0,
                    json.dumps(current.get("release_notes", [])),
                    now_iso,
                    updated_by,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return cls.get_platform_policy(platform)

    @classmethod
    def evaluate_update(
        cls,
        platform: str,
        current_version: Optional[str] = None,
        current_version_code: Optional[int] = None,
        *,
        now_utc: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Evaluate update eligibility and 48-hour mandatory enforcement using UTC server time."""
        server_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
        policy = cls.get_platform_policy(platform)
        manifest = load_static_manifest()

        latest_version = policy["latest_version"]
        latest_version_code = int(policy.get("version_code") or 1)
        min_supported = policy["minimum_supported_version"]
        pub_dt = parse_utc_iso(policy["release_published_at"], fallback=server_now)
        mand_dt = parse_utc_iso(policy["mandatory_after"], fallback=pub_dt + timedelta(hours=DEFAULT_GRACE_HOURS))
        critical = bool(policy["critical_security_update"])
        withdrawn = bool(policy["withdrawn"])
        verified = bool(policy["verified"])
        signed = bool(policy["signed"])
        has_verified_download = bool(verified and policy.get("download_url")) or (
            policy.get("distribution_channel") == "play_store" and bool(policy.get("play_store_url"))
        )
        # Separate public portal download availability (SHA-256 verified) from automatic native-updater
        # eligibility: Windows requires Authenticode signing and Android enforces production certificate pinning.
        updater_eligible = is_release_updater_eligible(platform, policy)

        cur_tuple = parse_version(current_version) if current_version else None
        latest_tuple = parse_version(latest_version)
        min_tuple = parse_version(min_supported)

        is_downgrade_blocked = bool(
            cur_tuple is not None
            and (
                cur_tuple > latest_tuple
                or (
                    cur_tuple == latest_tuple
                    and current_version_code is not None
                    and int(current_version_code) > latest_version_code
                )
            )
        )
        update_available = bool(
            not withdrawn
            and cur_tuple is not None
            and (
                cur_tuple < latest_tuple
                or (
                    cur_tuple == latest_tuple
                    and current_version_code is not None
                    and int(current_version_code) < latest_version_code
                )
            )
        )

        enforcement_level = "none"
        mandatory_update = False
        hours_remaining = 0.0
        hours_elapsed = max(0.0, (server_now - pub_dt).total_seconds() / 3600.0)
        message = "You are running the latest version."

        if withdrawn:
            enforcement_level = "none"
            mandatory_update = False
            update_available = False
            message = policy.get("withdrawn_reason") or "Latest release was temporarily withdrawn by administrators."
        elif cur_tuple is not None and not update_available:
            enforcement_level = "none"
            mandatory_update = False
            if is_downgrade_blocked:
                message = "Installed version is newer than published manifest; downgrade is prevented."
        elif update_available:
            below_minimum = cur_tuple is not None and cur_tuple < min_tuple
            remaining_sec = max(0.0, (mand_dt - server_now).total_seconds())
            hours_remaining = round(remaining_sec / 3600.0, 2)

            if critical:
                enforcement_level = "mandatory"
                mandatory_update = True
                hours_remaining = 0.0
                message = "Critical security update required immediately."
            elif below_minimum or server_now >= mand_dt:
                enforcement_level = "mandatory"
                mandatory_update = True
                hours_remaining = 0.0
                message = (
                    "Update grace period has expired (48h limit reached). Install required version to continue."
                    if server_now >= mand_dt
                    else f"Version {current_version} is below minimum supported version {min_supported}."
                )
            elif hours_elapsed >= REMINDER_THRESHOLD_HOURS:
                enforcement_level = "reminder"
                mandatory_update = False
                message = f"Update required soon: {hours_remaining:.1f}h remaining before mandatory enforcement."
            else:
                enforcement_level = "optional"
                mandatory_update = False
                message = f"Optional update available (48h grace window: {hours_remaining:.1f}h remaining)."

            # Safety guard: do not activate mandatory auto-update without an updater-eligible signed binary
            if mandatory_update and not updater_eligible:
                if has_verified_download:
                    logger.warning(
                        f"Mandatory update threshold reached for non-production-signed {platform} v{latest_version}; "
                        "keeping automatic updater enforcement inactive until production signing is verified."
                    )
                    enforcement_level = "reminder"
                    mandatory_update = False
                    message = (
                        f"Update available via official download portal (SHA-256 verified, {platform} production signature required). "
                        "Automatic mandatory update enforcement is paused pending production signing."
                    )
                else:
                    logger.warning(
                        f"Mandatory update threshold reached for {platform} v{latest_version}, "
                        "but no verified download asset is published yet; holding as reminder."
                    )
                    enforcement_level = "reminder"
                    mandatory_update = False
                    message = "Update required soon; awaiting verified installer artifact availability."

        return {
            "success": True,
            "platform": platform,
            "current_version": current_version,
            "current_version_code": current_version_code,
            "latest_version": latest_version,
            "version_code": latest_version_code,
            "minimum_supported_version": min_supported,
            "release_published_at": pub_dt.isoformat(),
            "mandatory_after": mand_dt.isoformat(),
            "server_time_utc": server_now.isoformat(),
            "hours_elapsed": round(hours_elapsed, 2),
            "hours_remaining": hours_remaining,
            "grace_period_hours": round(max(0.0, (mand_dt - pub_dt).total_seconds() / 3600.0), 2),
            "update_available": update_available,
            "enforcement_level": enforcement_level,
            "mandatory_update": mandatory_update,
            "critical_security_update": critical,
            "withdrawn": withdrawn,
            "withdrawn_reason": policy.get("withdrawn_reason"),
            "is_downgrade_blocked": is_downgrade_blocked,
            "message": message,
            "verified": verified,
            "signed": signed,
            "updater_eligible": updater_eligible,
            "filename": policy["filename"],
            "size_bytes": policy["size_bytes"],
            "sha256": policy["sha256"],
            "download_url": policy["download_url"] if (verified and not withdrawn) else None,
            "signature_thumbprint": policy["signature_thumbprint"],
            "play_store_url": policy["play_store_url"] if not withdrawn else None,
            "distribution_channel": policy["distribution_channel"],
            "portal_url": manifest.get("portal_url", "https://ai.hevikafunds.in"),
            "release_notes": policy["release_notes"],
            "requires_user_confirmation": True,
            "preserves_app_data": True,
            "offline_grace_policy": "allow_temporarily_on_network_error",
        }
