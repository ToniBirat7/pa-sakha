import {
  defaultPalette,
  font,
  type PaletteName,
  palettes,
  radius,
  space,
} from '@pa-sakha/ui/tokens'
import {
  createContext,
  createElement,
  type ReactNode,
  useContext,
  useEffect,
  useState,
} from 'react'
import { type ColorSchemeName, useColorScheme } from 'react-native'
import { devicePlatform } from './platform'

export type ThemeChoice = 'system' | 'light' | 'dark'

type ThemeStore = {
  get: (key: string) => Promise<string | null>
  set: (key: string, value: string) => Promise<void>
  remove: (key: string) => Promise<void>
}

const KEY = 'pa-sakha-theme'
const PALETTE_KEY = 'pa-sakha-palette'
const ThemeContext = createContext<{
  choice: ThemeChoice
  chooseTheme: (choice: ThemeChoice) => void
  palette: PaletteName
  choosePalette: (palette: PaletteName) => void
}>({
  choice: 'system',
  chooseTheme: () => {},
  palette: defaultPalette,
  choosePalette: () => {},
})

const isPalette = (name: string | null): name is PaletteName =>
  name !== null && Object.hasOwn(palettes, name)

export function resolveTheme(
  choice: ThemeChoice,
  system: ColorSchemeName | null,
): 'light' | 'dark' {
  return choice === 'system' ? (system === 'dark' ? 'dark' : 'light') : choice
}

export function ThemeProvider({
  children,
  store = devicePlatform.vault,
}: {
  children: ReactNode
  store?: ThemeStore
}) {
  const [choice, setChoice] = useState<ThemeChoice | null>(null)
  const [palette, setPalette] = useState<PaletteName>(defaultPalette)

  useEffect(() => {
    let current = true
    const saved = (key: string) => store.get(key).catch(() => null)
    void Promise.all([saved(KEY), saved(PALETTE_KEY)]).then(([theme, name]) => {
      if (!current) return
      if (isPalette(name)) setPalette(name)
      setChoice(theme === 'light' || theme === 'dark' ? theme : 'system')
    })
    return () => {
      current = false
    }
  }, [store])

  const chooseTheme = (next: ThemeChoice) => {
    setChoice(next)
    const saved = next === 'system' ? store.remove(KEY) : store.set(KEY, next)
    void saved.catch(() => {})
  }

  const choosePalette = (next: PaletteName) => {
    setPalette(next)
    void store.set(PALETTE_KEY, next).catch(() => {})
  }

  if (choice === null) return null
  return createElement(
    ThemeContext.Provider,
    { value: { choice, chooseTheme, palette, choosePalette } },
    children,
  )
}

export function useTheme() {
  const { choice, chooseTheme, palette, choosePalette } = useContext(ThemeContext)
  const scheme = resolveTheme(choice, useColorScheme())
  const color = palettes[palette][scheme]
  return { choice, chooseTheme, palette, choosePalette, scheme, color, font, radius, space }
}
