import { READERS, READERS_TITLE } from '@pa-sakha/ts-core'
import { Text } from 'react-native'
import { Card } from './components'
import { useTheme } from './theme'

/** Who reads a person's words (A-92), where they start and in Settings, as on the web. */
export function Readers() {
  const { color, font } = useTheme()
  return (
    <Card title={READERS_TITLE}>
      {READERS.map((line) => (
        <Text key={line} style={{ color: color.text, fontSize: font.size.sm }}>
          {line}
        </Text>
      ))}
    </Card>
  )
}
