import { useEffect } from 'react'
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
  const { color } = useTheme()
  useEffect(() => listenForActions((itemId, action) => session.act(itemId, action)), [])
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.bg }}>
      <Home session={session} notifier={deviceNotifier} inbox={inbox} />
    </SafeAreaView>
  )
}
