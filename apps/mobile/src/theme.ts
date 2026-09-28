import { colors, font, radius, space } from '@pa-sakha/ui/tokens'
import { useColorScheme } from 'react-native'

// The shared tokens (ADR 0008) as values, following the system theme.
export function useTheme() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light'
  return { color: colors[scheme], font, radius, space }
}
