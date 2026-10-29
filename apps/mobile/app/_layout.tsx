import { Stack } from 'expo-router'
import { ThemeProvider, useTheme } from '../src/theme'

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
  return (
    <ThemeProvider>
      <ThemedStack />
    </ThemeProvider>
  )
}
