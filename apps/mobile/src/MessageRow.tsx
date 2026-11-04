import { plainText, readReply, type Schemas, sentAt } from '@pa-sakha/ts-core'
import { memo, type RefObject, useMemo } from 'react'
import { Pressable, Text, View } from 'react-native'
import { Rise } from './Backdrop'
import { Icon, type IconName } from './Icon'
import { ReplyText } from './ReplyText'
import { useTheme } from './theme'

/** What a row can ask the chat to do. Read through a ref the chat refills each render, so the
 * rows keep the same props and are not drawn again for every keystroke or streamed chunk. */
export type RowActions = {
  toggle: (id: string, actions: boolean) => void
  copy: (text: string) => void
  sources: (used: Schemas['CitationOut'][]) => void
  read: (id: string, text: string) => void
  report: (id: string) => void
  withdraw: (id: string) => void
  link: (href: string) => void
}

const SHOW_MORE = [{ name: 'longpress', label: 'Show time and actions' }]

/** One message: the person's in a bubble, Sakha's across the width with its actions. */
export const MessageRow = memo(function MessageRow({
  message: m,
  divider,
  showTime,
  showActions,
  citations,
  reading,
  reported,
  actions,
}: {
  message: Schemas['MessageOut']
  divider: string
  showTime: boolean
  showActions: boolean
  citations: Schemas['CitationOut'][]
  reading: boolean
  reported: boolean
  actions: RefObject<RowActions>
}) {
  const { color, font, radius, space } = useTheme()
  const mine = m.role === 'user'
  // A reply is read once for its label, copy and reading aloud (ReplyText draws its own).
  const plain = useMemo(() => (mine ? m.text : plainText(readReply(m.text))), [mine, m.text])
  const toggle = () => actions.current.toggle(m.id, !mine)
  const more = {
    accessibilityActions: SHOW_MORE,
    onAccessibilityAction: toggle,
    onLongPress: toggle,
  }
  const small = { color: color.textMuted, fontSize: font.size.sm }
  const action = (name: IconName, label: string, onPress: () => void, lit = false) => (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={{
        minWidth: 44,
        minHeight: 44,
        borderRadius: radius.sm,
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Icon name={name} size={16} color={lit ? color.accent : color.textMuted} />
    </Pressable>
  )

  return (
    <Rise>
      <View style={{ gap: space.sm }}>
        {divider ? (
          <View style={{ alignItems: 'center', marginVertical: space.sm }}>
            <Text style={small}>{divider}</Text>
          </View>
        ) : null}

        {mine ? (
          <Pressable
            accessibilityLabel={`You: ${m.text}`}
            {...more}
            style={{
              alignSelf: 'flex-end',
              maxWidth: '82%',
              backgroundColor: color.surfaceMuted,
              borderRadius: radius.lg,
              paddingHorizontal: space.lg,
              paddingVertical: space.md,
              gap: space.xs,
            }}
          >
            <Text
              style={{
                color: color.text,
                fontSize: font.size.md,
                lineHeight: font.size.md * font.lineHeight,
              }}
            >
              {m.text}
            </Text>
            {showTime ? (
              <Text style={[small, { alignSelf: 'flex-end' }]}>{sentAt(m.at)}</Text>
            ) : null}
          </Pressable>
        ) : (
          <Pressable
            accessibilityLabel={`Sakha: ${plain}`}
            {...more}
            style={{ width: '100%', paddingVertical: space.xs, gap: space.xs }}
          >
            {m.kind === 'chat:late' ? <Text style={small}>Answered later</Text> : null}
            <ReplyText text={m.text} onLink={(href) => actions.current.link(href)} />
            {showTime ? <Text style={small}>{sentAt(m.at)}</Text> : null}
            {showActions ? (
              <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: space.xs }}>
                {action('copy', 'Copy reply', () => actions.current.copy(plain))}
                {citations.length
                  ? action('book', 'Sources', () => actions.current.sources(citations))
                  : null}
                {action(
                  reading ? 'x' : 'volume',
                  reading ? 'Stop reading' : 'Read aloud',
                  () => actions.current.read(m.id, plain),
                  reading,
                )}
                {reported
                  ? action(
                      'check',
                      `Withdraw report for Sakha reply: ${m.text.slice(0, 60)}`,
                      () => actions.current.withdraw(m.id),
                      true,
                    )
                  : action('flag', `Report Sakha reply: ${m.text.slice(0, 60)}`, () =>
                      actions.current.report(m.id),
                    )}
              </View>
            ) : null}
          </Pressable>
        )}
      </View>
    </Rise>
  )
})
