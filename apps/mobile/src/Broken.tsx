import type { ErrorBoundaryProps } from 'expo-router'
import { Text, View } from 'react-native'
import { Button } from './components'
import { ThemeProvider, useTheme } from './theme'

function Broken({ retry }: { retry: () => Promise<void> }) {
  const { color, space, font } = useTheme()
  return (
    <View
      style={{
        flex: 1,
        justifyContent: 'center',
        gap: space.md,
        padding: space.lg,
        backgroundColor: color.bg,
      }}
    >
      <Text accessibilityRole="header" style={{ color: color.text, fontSize: font.size.lg }}>
        This screen stopped working.
      </Text>
      <Text style={{ color: color.textMuted, fontSize: font.size.md }}>
        What you already sent is kept.
      </Text>
      <Button label="Open it again" onPress={() => void retry()} />
    </View>
  )
}

/** Whatever breaks while a screen is drawn shows this, never a blank app: the root layout
 * exports it as expo-router's boundary for every route under it. */
export function ErrorBoundary({ retry }: ErrorBoundaryProps) {
  return (
    <ThemeProvider>
      <Broken retry={retry} />
    </ThemeProvider>
  )
}
