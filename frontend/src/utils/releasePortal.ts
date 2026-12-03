export const ANDROID_DEBUG_CERT_SHA256 =
  'FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C';
export const PRODUCTION_ANDROID_CERT_SHA256 =
  '1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9';

export interface ReleaseAssetInfo {
  version: string;
  version_code?: number | null;
  filename: string;
  size_bytes: number;
  sha256: string;
  download_url: string | null;
  verified: boolean;
  signed?: boolean;
  signature_thumbprint?: string | null;
  min_os: string;
  release_notes?: string[];
}

export function normalizeHexThumbprint(value?: string | null): string {
  return (value || '').replace(/:/g, '').trim().toUpperCase();
}

export function isValidReleaseVersion(value?: string | null): boolean {
  if (!value || typeof value !== 'string') return false;
  return /^v?\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9.-]+)?$/.test(value.trim());
}

export function isValidSha256Hex(value?: string | null): boolean {
  return /^[0-9A-F]{64}$/.test(normalizeHexThumbprint(value));
}

export function isValidHttpsReleaseUrl(url?: string | null): boolean {
  if (!url || typeof url !== 'string') return false;
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === 'https:' && Boolean(parsed.hostname);
  } catch {
    return false;
  }
}

export function isProductionSignedAndroidAsset(asset: ReleaseAssetInfo): boolean {
  if (asset.signed !== true) return false;
  const thumb = normalizeHexThumbprint(asset.signature_thumbprint);
  return (
    isValidSha256Hex(thumb) &&
    thumb !== ANDROID_DEBUG_CERT_SHA256 &&
    thumb === PRODUCTION_ANDROID_CERT_SHA256
  );
}

export function canDownloadReleaseAsset(
  asset: ReleaseAssetInfo,
  platform: 'windows' | 'android'
): boolean {
  if (asset.verified !== true) return false;
  if (!isValidReleaseVersion(asset.version)) return false;
  if (!isValidHttpsReleaseUrl(asset.download_url)) return false;
  if (
    typeof asset.size_bytes !== 'number' ||
    !Number.isFinite(asset.size_bytes) ||
    asset.size_bytes <= 0
  ) {
    return false;
  }
  if (!isValidSha256Hex(asset.sha256)) return false;

  if (platform === 'android') {
    if (
      typeof asset.version_code !== 'number' ||
      !Number.isInteger(asset.version_code) ||
      asset.version_code < 1
    ) {
      return false;
    }
    return isProductionSignedAndroidAsset(asset);
  }

  return true;
}
