/** The voice home palette (docs/product/voice-home-design.md): a dark room lit by one small lamp.
 * Holds its own warm dark colours in both light and dark system themes. */
export const vh = {
  ink: '#14110f',
  inkRaised: '#1d1814',
  text: '#f3ede4',
  muted: '#b3a898',
  ahead: 'rgba(243, 237, 228, 0.36)',
  line: 'rgba(255, 214, 170, 0.12)',
  lineStrong: 'rgba(255, 196, 130, 0.38)',
  gold: '#ffb547',
  goldSoft: 'rgba(255, 181, 71, 0.16)',
  ember: '#ff7a2f',
  emberDeep: '#c2451a',
  warmText: '#ffe6c4',
  core: '#fffaf0',
  amber: '#f2c66d',
  amberSoft: 'rgba(242, 198, 109, 0.14)',
  cardBg: 'rgba(255, 240, 220, 0.045)',
  diyoRim: '#d48856',
  diyoClay: '#7a3519',
  diyoBase: '#4a1f0e',
} as const

/**
 * Wave visual tokens (Report 37, A24): four harmonic colors aligned with the Dusk theme.
 * Kept in one central place so swapping or syncing themes is a one-line edit.
 */
export const waveColors = {
  harmonics: ['#f4b23e', '#8ec5ea', '#7fd1a4', '#f28c7a'] as const,
  primary: '#f4b23e',
  trouble: '#f4978a',
} as const
