import { SafeAreaView } from 'react-native-safe-area-context'
import { Home } from '../src/Home'
import { API_URL, devicePlatform } from '../src/platform'
import { Session } from '../src/session'

const session = new Session(API_URL, devicePlatform)

export default function Index() {
  return (
    <SafeAreaView style={{ flex: 1 }}>
      <Home session={session} />
    </SafeAreaView>
  )
}
