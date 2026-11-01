import { colors, wave } from '@pa-sakha/ui/tokens'

/** The voice home palette (docs/product/design-system.md, A-90): night-blue ground with marigold accent.
 * Uses the Dusk dark theme tokens in both system themes (mirroring web's data-night). */
export const vh = {
  ink: colors.dark.bg,
  inkRaised: colors.dark.surface,
  surfaceMuted: colors.dark.surfaceMuted,
  text: colors.dark.text,
  muted: colors.dark.textMuted,
  ahead: 'rgba(237, 239, 244, 0.38)',
  line: colors.dark.border,
  lineStrong: 'rgba(244, 178, 62, 0.38)',
  gold: colors.dark.accentFill,
  goldSoft: colors.dark.accentSoft,
  accent: colors.dark.accent,
  accentFill: colors.dark.accentFill,
  accentText: colors.dark.accentText,
  warmText: colors.dark.text,
  amber: colors.dark.warning,
  amberSoft: colors.dark.warningSoft,
  cardBg: colors.dark.surface,
  danger: colors.dark.danger,
  dangerSoft: colors.dark.dangerSoft,
} as const

/**
 * Wave visual tokens (Report 37, A24, A26): four harmonic colors aligned with the Dusk theme.
 * Kept in one central place so swapping or syncing themes is a one-line edit.
 */
export const waveColors = {
  harmonics: [wave.marigold, wave.sky, '#7FD1A4', wave.rose] as const,
  primary: wave.marigold,
  trouble: colors.dark.danger,
} as const
