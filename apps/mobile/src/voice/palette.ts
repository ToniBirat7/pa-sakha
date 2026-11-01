import { defaultPalette, type PaletteName, palettes, wave } from '@pa-sakha/ui/tokens'
import { useTheme } from '../theme'

export type PaletteColors =
  | (typeof palettes)[PaletteName]['light']
  | (typeof palettes)[PaletteName]['dark']

/** Voice palette derived from active theme colors (Report 39, A30, A-91). */
export function voicePalette(color: PaletteColors) {
  return {
    ink: color.bg,
    inkRaised: color.surface,
    surfaceMuted: color.surfaceMuted,
    text: color.text,
    muted: color.textMuted,
    ahead: color.textMuted,
    line: color.border,
    lineStrong: color.accent,
    gold: color.accentFill,
    goldSoft: color.accentSoft,
    accent: color.accent,
    accentFill: color.accentFill,
    accentText: color.accentText,
    warmText: color.text,
    amber: color.warning,
    amberSoft: color.warningSoft,
    cardBg: color.surface,
    danger: color.danger,
    dangerSoft: color.dangerSoft,
  } as const
}

/** Hook to follow the user's chosen palette and mode. */
export function useVoicePalette() {
  const { color } = useTheme()
  return voicePalette(color)
}

/** Default voice palette adhering to defaultPalette */
export const vh = voicePalette(palettes[defaultPalette].dark)

/**
 * The wave's four harmonics in the design system's colours (docs/product/design-system.md):
 * marigold, rose, sky, marigold. `SakhaWaveView.kt` draws the same four.
 */
export const waveColors = {
  harmonics: [wave.marigold, wave.rose, wave.sky, wave.marigold] as const,
  primary: wave.marigold,
  trouble: palettes[defaultPalette].dark.danger,
} as const
