// One source for every client (ADR 0008): the web reads these as CSS variables, the apps as
// values. Semantic names only; a component never uses a raw colour.

export type Theme = 'light' | 'dark'

// "Dusk" (A-90, docs/product/design-system.md): a night-blue ground and one marigold accent.
// `accent` is the accent as text, icons and borders; `accentFill` is a marigold surface, always
// with `accentText` on it.
export const colors = {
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
  },
} as const

// The listening wave's three harmonics, the same in both themes (decoration, not text).
export const wave = { marigold: '#F4B23E', rose: '#F28C7A', sky: '#8EC5EA' } as const

export type ColorToken = keyof (typeof colors)['light']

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
  ['accent', 'accentSoft'],
  ['success', 'successSoft'],
  ['warning', 'warningSoft'],
  ['danger', 'dangerSoft'],
  ['danger', 'surface'],
  ['textMuted', 'surfaceMuted'],
  ['success', 'surface'],
  ['warning', 'surface'],
]
