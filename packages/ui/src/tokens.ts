// One source for every client (ADR 0008): the web reads these as CSS variables, the apps as
// values. Semantic names only; a component never uses a raw colour.

export type Theme = 'light' | 'dark'

// Palettes the person picks from (A-91); each has a light and a dark form, and the light or
// dark choice is separate. `accent` is the accent as text, icons and borders; `accentFill` is an
// accent surface, always with `accentText` on it.
//
// "Classic" (the default): neutral greys with black or white as the accent, the look of the
// leading chat apps (report 39).
const classic = {
  light: {
    bg: '#FFFFFF',
    surface: '#F9F9F9',
    surfaceMuted: '#F0F0F0',
    text: '#0D0D0D',
    textMuted: '#5D5D5D',
    border: '#E3E3E3',
    accent: '#0D0D0D',
    accentFill: '#0D0D0D',
    accentText: '#FFFFFF',
    accentSoft: '#ECECEC',
    success: '#1A7046',
    successSoft: '#E2F3E9',
    warning: '#7A4F00',
    warningSoft: '#FAEFD6',
    danger: '#B3261E',
    dangerSoft: '#FBE5E2',
    focus: '#0D0D0D',
    accentFillEnd: '#3A3A3A',
    glowA: '#DCE6FF99',
    glowB: '#FFE3D699',
  },
  dark: {
    bg: '#212121',
    surface: '#2A2A2A',
    surfaceMuted: '#303030',
    text: '#ECECEC',
    textMuted: '#B4B4B4',
    border: '#3D3D3D',
    accent: '#ECECEC',
    accentFill: '#ECECEC',
    accentText: '#0D0D0D',
    accentSoft: '#3A3A3A',
    success: '#7FD1A4',
    successSoft: '#1D3328',
    warning: '#F2C66D',
    warningSoft: '#3A3220',
    danger: '#F4978A',
    dangerSoft: '#3D2422',
    focus: '#ECECEC',
    accentFillEnd: '#BDBDBD',
    glowA: '#3B4A7A4D',
    glowB: '#5A3B4A40',
  },
} as const

// "Dusk" (A-90, docs/product/design-system.md): a night-blue ground and one marigold accent.
const dusk = {
  light: {
    bg: '#F4F5F8',
    surface: '#FFFFFF',
    surfaceMuted: '#E9ECF2',
    text: '#131A27',
    textMuted: '#535C6E',
    border: '#D3D8E2',
    accent: '#8F5300',
    accentFill: '#F4B23E', // marigold
    accentText: '#1A1205',
    accentSoft: '#FBEBCB',
    success: '#1F6B45',
    successSoft: '#E0F0E6',
    warning: '#7A4F00',
    warningSoft: '#F8EDD2',
    danger: '#A8322A',
    dangerSoft: '#F9E3E0',
    focus: '#8F5300',
    accentFillEnd: '#F28C7A',
    glowA: '#F4B23E40',
    glowB: '#8EC5EA4D',
  },
  dark: {
    bg: '#0E1320', // night blue
    surface: '#161C2B',
    surfaceMuted: '#1E2638',
    text: '#EDEFF4',
    textMuted: '#9AA3B5',
    border: '#2A3346',
    accent: '#F4B23E',
    accentFill: '#F4B23E',
    accentText: '#1A1205',
    accentSoft: '#2E2614',
    success: '#7FD1A4',
    successSoft: '#15302A',
    warning: '#F2C66D',
    warningSoft: '#2E2814',
    danger: '#F4978A',
    dangerSoft: '#3A2024',
    focus: '#F4B23E',
    accentFillEnd: '#F28C7A',
    glowA: '#F4B23E26',
    glowB: '#3A5BA04D',
  },
} as const

// "Midnight": true black for OLED screens; its light form is Classic's.
const midnight = {
  light: classic.light,
  dark: {
    bg: '#000000',
    surface: '#0E0E0E',
    surfaceMuted: '#1A1A1A',
    text: '#F5F5F5',
    textMuted: '#A3A3A3',
    border: '#2A2A2A',
    accent: '#F5F5F5',
    accentFill: '#F5F5F5',
    accentText: '#000000',
    accentSoft: '#262626',
    success: '#7FD1A4',
    successSoft: '#12261C',
    warning: '#F2C66D',
    warningSoft: '#2A2416',
    danger: '#F4978A',
    dangerSoft: '#2E1A18',
    focus: '#F5F5F5',
    accentFillEnd: '#BDBDBD',
    glowA: '#2A3A6A66',
    glowB: '#1E4A5A4D',
  },
} as const

// "Sky": cool greys and one blue accent.
const sky = {
  light: {
    bg: '#F8FAFD',
    surface: '#FFFFFF',
    surfaceMuted: '#EDF1F8',
    text: '#1B1C1F',
    textMuted: '#4A5160',
    border: '#D6DEEA',
    accent: '#2257C4',
    accentFill: '#2257C4',
    accentText: '#FFFFFF',
    accentSoft: '#DDE7FA',
    success: '#1A7046',
    successSoft: '#E2F3E9',
    warning: '#7A4F00',
    warningSoft: '#FAEFD6',
    danger: '#B3261E',
    dangerSoft: '#FBE5E2',
    focus: '#2257C4',
    accentFillEnd: '#2F6BD8',
    glowA: '#BFD6FF99',
    glowB: '#D7F0FF99',
  },
  dark: {
    bg: '#131416',
    surface: '#1E1F22',
    surfaceMuted: '#282A2E',
    text: '#E3E3E6',
    textMuted: '#A8ABB3',
    border: '#35383E',
    accent: '#A9C4F5',
    accentFill: '#A9C4F5',
    accentText: '#0A2A66',
    accentSoft: '#1F2C44',
    success: '#7FD1A4',
    successSoft: '#15302A',
    warning: '#F2C66D',
    warningSoft: '#2E2814',
    danger: '#F4978A',
    dangerSoft: '#3A2024',
    focus: '#A9C4F5',
    accentFillEnd: '#7FA8F0',
    glowA: '#1F3A7A66',
    glowB: '#16405A4D',
  },
} as const

// "Aurora" (the default since 2026-11-03, the founder: "not plain white, gradients"): the wave's
// marigold, rose and sky as soft glows behind every screen, a warm ground, and the main actions
// in a marigold to rose gradient. `glowA` and `glowB` are decoration, never behind text alone.
const aurora = {
  light: {
    bg: '#FBF8F4',
    surface: '#FFFFFF',
    surfaceMuted: '#F3EEE8',
    text: '#1B1622',
    textMuted: '#5E5668',
    border: '#E7DFD6',
    accent: '#9A4A1F',
    accentFill: '#F4B23E',
    accentText: '#241306',
    accentSoft: '#FCEBD9',
    success: '#1A6B44',
    successSoft: '#E2F2E8',
    warning: '#7A4F00',
    warningSoft: '#F9EDD3',
    danger: '#A8322A',
    dangerSoft: '#FAE3DF',
    focus: '#9A4A1F',
    accentFillEnd: '#F28C7A',
    glowA: '#F4B23E38',
    glowB: '#8EC5EA4D',
  },
  dark: {
    bg: '#110E1A',
    surface: '#1A1626',
    surfaceMuted: '#241F33',
    text: '#F1ECF6',
    textMuted: '#A9A1B8',
    border: '#332C45',
    accent: '#F6C06A',
    accentFill: '#F4B23E',
    accentText: '#1E1206',
    accentSoft: '#3A2A1C',
    success: '#7FD1A4',
    successSoft: '#16302A',
    warning: '#F2C66D',
    warningSoft: '#352B16',
    danger: '#F4978A',
    dangerSoft: '#3D2226',
    focus: '#F6C06A',
    accentFillEnd: '#F28C7A',
    glowA: '#F28C7A2E',
    glowB: '#6C5CE740',
  },
} as const

export const palettes = { aurora, classic, dusk, midnight, sky } as const
export type PaletteName = keyof typeof palettes
export const paletteLabels: Record<PaletteName, string> = {
  aurora: 'Aurora',
  classic: 'Classic',
  dusk: 'Dusk',
  midnight: 'Midnight',
  sky: 'Sky',
}
export const defaultPalette: PaletteName = 'aurora'

// The web's palette before the person picks one: the default, Aurora.
export const colors = aurora

// The listening wave's three harmonics, the same in both themes (decoration, not text).
export const wave = { marigold: '#F4B23E', rose: '#F28C7A', sky: '#8EC5EA' } as const

export type ColorToken = keyof (typeof colors)['light']
export type Palette = { readonly [T in Theme]: { readonly [K in ColorToken]: string } }

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const
export const radius = { sm: 6, md: 10, lg: 16, pill: 999 } as const
// Anek is one design for Latin and Devanagari (OFL-1.1, A-88); Devanagari needs 1.6 or more.
export const font = {
  family:
    "'Anek Latin Variable', 'Anek Devanagari Variable', 'Noto Sans', 'Noto Sans Devanagari', system-ui, sans-serif",
  mono: "'JetBrains Mono Variable', ui-monospace, 'SFMono-Regular', Menlo, monospace",
  size: { sm: 13, md: 15, lg: 18, xl: 24, xxl: 30, display: 40 },
  weight: { regular: 400, medium: 500, bold: 650 },
  lineHeight: 1.6,
} as const

// Durations in ms and one easing; under reduced motion a change is instant.
export const motion = {
  fast: 120,
  base: 240,
  slow: 600,
  wave: 800,
  ease: 'cubic-bezier(0.22, 1, 0.36, 1)',
} as const

// Text and fill pairs that must stay readable: [foreground, background], WCAG AA 4.5:1.
export const contrastPairs: ReadonlyArray<readonly [ColorToken, ColorToken]> = [
  ['text', 'bg'],
  ['text', 'surface'],
  ['text', 'surfaceMuted'],
  ['textMuted', 'bg'],
  ['textMuted', 'surface'],
  ['accent', 'bg'],
  ['accent', 'surface'],
  ['accentText', 'accentFill'],
  ['accentText', 'accentFillEnd'],
  ['accent', 'accentSoft'],
  ['success', 'successSoft'],
  ['warning', 'warningSoft'],
  ['danger', 'dangerSoft'],
  ['danger', 'surface'],
  ['textMuted', 'surfaceMuted'],
  ['success', 'surface'],
  ['warning', 'surface'],
]
