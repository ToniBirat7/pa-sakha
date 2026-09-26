// One source for every client (ADR 0008): the web reads these as CSS variables, the apps as
// values. Semantic names only; a component never uses a raw colour.

export type Theme = 'light' | 'dark'

export const colors = {
  light: {
    bg: '#FBF8F3', // warm paper
    surface: '#FFFFFF',
    surfaceMuted: '#F2EDE4',
    text: '#1F2328',
    textMuted: '#5A5F66',
    border: '#DDD5C8',
    accent: '#1F5C7A', // Himalayan blue
    accentText: '#FFFFFF',
    accentSoft: '#E1EEF4',
    success: '#2E6B3F',
    successSoft: '#E3F1E6',
    warning: '#8A5A00',
    warningSoft: '#FBF0D9',
    danger: '#A32A2A',
    dangerSoft: '#FAE3E1',
    focus: '#1F5C7A',
  },
  dark: {
    bg: '#15171A',
    surface: '#1D2024',
    surfaceMuted: '#262A2F',
    text: '#ECEAE6',
    textMuted: '#A7ACB2',
    border: '#353A40',
    accent: '#8CC3DD',
    accentText: '#0E2230',
    accentSoft: '#1F3440',
    success: '#8ED3A0',
    successSoft: '#1E3325',
    warning: '#F2C66D',
    warningSoft: '#3A3020',
    danger: '#F2A09A',
    dangerSoft: '#3D2322',
    focus: '#8CC3DD',
  },
} as const

export type ColorToken = keyof (typeof colors)['light']

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const
export const radius = { sm: 6, md: 10, lg: 16, pill: 999 } as const
export const font = {
  family:
    "'Inter', 'Noto Sans', 'Noto Sans Devanagari', system-ui, -apple-system, 'Segoe UI', sans-serif",
  size: { sm: 13, md: 15, lg: 18, xl: 24, xxl: 30 },
  weight: { regular: 400, medium: 500, bold: 650 },
  lineHeight: 1.5,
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
  ['accentText', 'accent'],
  ['accent', 'accentSoft'],
  ['success', 'successSoft'],
  ['warning', 'warningSoft'],
  ['danger', 'dangerSoft'],
  ['danger', 'surface'],
]
