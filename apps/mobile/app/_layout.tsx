import { useFonts } from 'expo-font'
import { Stack } from 'expo-router'
import { ThemeProvider, useTheme } from '../src/theme'

export { ErrorBoundary } from '../src/Broken'

function ThemedStack() {
  // The app is drawn edge to edge: the stack paints the theme behind the system bars, and the
  // clock and icons stay readable (dark on the light theme, light on the dark one).
  const { color, scheme } = useTheme()
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: color.bg },
        statusBarStyle: scheme === 'dark' ? 'light' : 'dark',
      }}
    />
  )
}

export default function Layout() {
  const [fontsLoaded] = useFonts({
    'Anek Latin Variable': require('../assets/fonts/AnekLatin-Variable.ttf'),
    'Anek Devanagari Variable': require('../assets/fonts/AnekDevanagari-Variable.ttf'),
    'JetBrains Mono Variable': require('../assets/fonts/JetBrainsMono-Variable.ttf'),
  })

  if (!fontsLoaded) return null

  return (
    <ThemeProvider>
      <ThemedStack />
    </ThemeProvider>
  )
}
