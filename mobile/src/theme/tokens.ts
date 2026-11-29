/**
 * HEVIKA AI Mobile Design System Tokens.
 * Dark-first futuristic palette with cyan and violet accents.
 */

export const colors = {
  // Canvas & Backgrounds
  background: '#07090e',
  backgroundElevated: '#0c101a',
  backgroundCard: '#111726',
  backgroundOverlay: 'rgba(7, 9, 14, 0.92)',

  // Brand Accents
  cyan: '#00f0ff',
  cyanMuted: 'rgba(0, 240, 255, 0.15)',
  cyanBorder: 'rgba(0, 240, 255, 0.35)',
  
  violet: '#8a2be2',
  violetMuted: 'rgba(138, 43, 226, 0.15)',
  violetBorder: 'rgba(138, 43, 226, 0.35)',

  // Status Colors
  emerald: '#10b981',
  emeraldMuted: 'rgba(16, 185, 129, 0.15)',
  amber: '#f59e0b',
  amberMuted: 'rgba(245, 158, 11, 0.15)',
  rose: '#f43f5e',
  roseMuted: 'rgba(244, 63, 94, 0.15)',

  // Typography & Neutrals
  textPrimary: '#ffffff',
  textSecondary: '#94a3b8',
  textMuted: '#64748b',
  borderSubtle: '#1e293b',
  borderStrong: '#334155',
};

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
};

export const radii = {
  xs: 4,
  sm: 6,
  md: 12,
  lg: 18,
  xl: 24,
  full: 9999,
};

export const typography = {
  h1: { fontSize: 26, fontWeight: '700' as const, color: colors.textPrimary },
  h2: { fontSize: 20, fontWeight: '600' as const, color: colors.textPrimary },
  h3: { fontSize: 16, fontWeight: '600' as const, color: colors.textPrimary },
  body: { fontSize: 14, fontWeight: '400' as const, color: colors.textSecondary },
  bodyBold: { fontSize: 14, fontWeight: '600' as const, color: colors.textPrimary },
  caption: { fontSize: 12, fontWeight: '400' as const, color: colors.textMuted },
  mono: { fontSize: 12, fontWeight: '500' as const, fontFamily: 'monospace', color: colors.cyan },
};

export const shadows = {
  glowCyan: {
    shadowColor: colors.cyan,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 10,
    elevation: 8,
  },
  glowViolet: {
    shadowColor: colors.violet,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 10,
    elevation: 8,
  },
  card: {
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.4,
    shadowRadius: 6,
    elevation: 4,
  },
};
