import { colors, font, radius, space } from '@pa-sakha/ui/tokens'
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
const ThemeContext = createContext<{
  choice: ThemeChoice
  chooseTheme: (choice: ThemeChoice) => void
}>({ choice: 'system', chooseTheme: () => {} })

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

  useEffect(() => {
    let current = true
    store.get(KEY).then(
      (saved) => {
        if (current) setChoice(saved === 'light' || saved === 'dark' ? saved : 'system')
      },
      () => {
        if (current) setChoice('system')
      },
    )
    return () => {
      current = false
    }
  }, [store])

  const chooseTheme = (next: ThemeChoice) => {
    setChoice(next)
    const saved = next === 'system' ? store.remove(KEY) : store.set(KEY, next)
    void saved.catch(() => {})
  }

  if (choice === null) return null
  return createElement(ThemeContext.Provider, { value: { choice, chooseTheme } }, children)
}

export function useTheme() {
  const { choice, chooseTheme } = useContext(ThemeContext)
  const scheme = resolveTheme(choice, useColorScheme())
  return { choice, chooseTheme, scheme, color: colors[scheme], font, radius, space }
}
