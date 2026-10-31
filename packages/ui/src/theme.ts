import { type ColorToken, colors, font, motion, radius, space, wave } from './tokens'

const kebab = (name: string) => name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)

function block(theme: 'light' | 'dark'): string {
  const lines = Object.entries(colors[theme]).map(([k, v]) => `  --ps-${kebab(k)}: ${v};`)
  return lines.join('\n')
}

/** CSS variables for both themes: light by default, dark by the system setting unless the
 * page forces a theme with data-theme, and dark always inside data-night. Inject once at
 * startup. */
export function themeCss(): string {
  const fixed = [
    ...Object.entries(space).map(([k, v]) => `  --ps-space-${k}: ${v}px;`),
    ...Object.entries(radius).map(([k, v]) => `  --ps-radius-${k}: ${v}px;`),
    ...Object.entries(font.size).map(([k, v]) => `  --ps-font-${k}: ${v}px;`),
    `  --ps-font-family: ${font.family};`,
    `  --ps-font-mono: ${font.mono};`,
    ...Object.entries(wave).map(([k, v]) => `  --ps-wave-${k}: ${v};`),
    ...Object.entries(motion).map(([k, v]) =>
      typeof v === 'number' ? `  --ps-motion-${k}: ${v}ms;` : `  --ps-motion-${k}: ${v};`,
    ),
    `  --ps-line-height: ${font.lineHeight};`,
  ].join('\n')
  return [
    `:root {\n${fixed}\n${block('light')}\n  color-scheme: light;\n}`,
    `@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="light"]) {\n${block('dark')}\n  color-scheme: dark;\n  }\n}`,
    `:root[data-theme="dark"] {\n${block('dark')}\n  color-scheme: dark;\n}`,
    // The voice home is night in both themes (docs/product/design-system.md).
    `[data-night] {\n${block('dark')}\n  color-scheme: dark;\n}`,
  ].join('\n\n')
}

export const cssVar = (token: ColorToken) => `var(--ps-${kebab(token)})`
