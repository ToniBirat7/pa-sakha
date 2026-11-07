import { LEGAL_PAGES, type LegalPage, READERS, READERS_TITLE } from '@pa-sakha/ts-core'
import { Linking, Pressable, Text, View } from 'react-native'
import { Card } from './components'
import { useTheme } from './theme'

/** Who reads a person's words (A-92), where they start and in Settings, as on the web, with
 * the privacy policy and terms the API serves (ADR 0039) opened in the browser. */
export function Readers({ pageUrl }: { pageUrl?: (name: LegalPage) => string }) {
  const { color, font, space } = useTheme()
  return (
    <Card title={READERS_TITLE}>
      {READERS.map((line) => (
        <Text key={line} style={{ color: color.text, fontSize: font.size.sm }}>
          {line}
        </Text>
      ))}
      {pageUrl ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', columnGap: space.lg }}>
          {LEGAL_PAGES.map((page) => (
            <Pressable
              key={page.name}
              accessibilityRole="link"
              style={{ minHeight: 44, justifyContent: 'center' }}
              onPress={() => void Linking.openURL(pageUrl(page.name))}
            >
              <Text
                style={{
                  color: color.accent,
                  fontSize: font.size.sm,
                  textDecorationLine: 'underline',
                }}
              >
                {page.label}
              </Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </Card>
  )
}
