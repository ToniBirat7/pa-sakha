import { Stack } from 'expo-router'
import { useColorScheme } from 'react-native'
import { useTheme } from '../src/theme'

export default function Layout() {
  // The app is drawn edge to edge: the stack paints the theme behind the system bars, and the
  // clock and icons stay readable (dark on the light theme, light on the dark one).
  const { color } = useTheme()
  const dark = useColorScheme() === 'dark'
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: color.bg },
        statusBarStyle: dark ? 'light' : 'dark',
      }}
    />
  )
}
