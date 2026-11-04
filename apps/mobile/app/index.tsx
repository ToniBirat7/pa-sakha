import { defaultPalette, palettes } from '@pa-sakha/ui/tokens'
import * as SystemUI from 'expo-system-ui'
import { useEffect, useState } from 'react'
import { StatusBar } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { Home } from '../src/Home'
import { listenForIncoming, takeIncoming } from '../src/incoming'
import { deviceNotifier, listenForActions } from '../src/notifier'
import { API_URL, devicePlatform } from '../src/platform'
import { Session } from '../src/session'
import { useTheme } from '../src/theme'

const session = new Session(API_URL, devicePlatform)
const inbox = { take: takeIncoming, listen: listenForIncoming }

export default function Index() {
  // Android draws apps edge to edge: the theme colours the strips behind the system bars too.
  const { color, scheme } = useTheme()
  const [darkRoom, setDarkRoom] = useState(false)
  const bg = darkRoom ? palettes[defaultPalette].dark.bg : color.bg
  const barStyle = darkRoom || scheme === 'dark' ? 'light-content' : 'dark-content'
  useEffect(() => listenForActions((itemId, action) => session.act(itemId, action)), [])
  useEffect(() => {
    void SystemUI.setBackgroundColorAsync(bg).catch(() => {})
  }, [bg])
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: bg }}>
      <StatusBar barStyle={barStyle} backgroundColor={bg} />
      <Home session={session} notifier={deviceNotifier} inbox={inbox} onDarkRoom={setDarkRoom} />
    </SafeAreaView>
  )
}
