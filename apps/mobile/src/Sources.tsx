import type { Schemas } from '@pa-sakha/ts-core'
import { useState } from 'react'
import { Modal, Pressable, ScrollView, Text, TextInput, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { Button } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

type Citation = Schemas['CitationOut']

export type SourcesSession = Pick<Session, 'correct' | 'deleteFact'>

export const citationText = (c: Citation) => `${c.subject} ${c.predicate} ${c.value}`

/** What Sakha used for a reply (report 40, item 3): each cited fact in words, with correct and
 * forget beside it. Forgetting always takes a second tap here, since a citation does not say
 * whether the fact is a sensitive one. */
export function Sources({
  citations,
  session,
  onClose,
}: {
  citations: Citation[]
  session: SourcesSession
  onClose: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const insets = useSafeAreaInsets()
  const [shown, setShown] = useState(citations)
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [forgetting, setForgetting] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const act = async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const save = (c: Citation) =>
    act(async () => {
      const value = draft.trim()
      await session.correct(c.fact_id, value)
      setShown((now) => now.map((x) => (x.fact_id === c.fact_id ? { ...x, value } : x)))
      setEditing(null)
    })

  const forget = (c: Citation) =>
    act(async () => {
      await session.deleteFact(c.fact_id)
      setShown((now) => now.filter((x) => x.fact_id !== c.fact_id))
      setForgetting(null)
    })

  const line = { color: color.text, fontSize: font.size.md }
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: '#0008' }}>
        <ScrollView
          accessibilityViewIsModal
          keyboardShouldPersistTaps="handled"
          style={{ maxHeight: '80%' }}
          contentContainerStyle={{
            backgroundColor: color.surface,
            borderTopLeftRadius: radius.lg,
            borderTopRightRadius: radius.lg,
            padding: space.lg,
            paddingBottom: insets.bottom + space.lg, // clear of the navigation bar
            gap: space.md,
          }}
        >
          <Text
            accessibilityRole="header"
            style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
          >
            What Sakha used
          </Text>
          {shown.length ? null : (
            <Text style={line}>Nothing left here: Sakha no longer knows these.</Text>
          )}
          {shown.map((c) => (
            <View
              key={c.fact_id}
              style={{
                gap: space.xs,
                borderTopColor: color.border,
                borderTopWidth: 1,
                paddingTop: space.sm,
              }}
            >
              <Text style={line}>{citationText(c)}</Text>
              {editing === c.fact_id ? (
                <View style={{ gap: space.xs }}>
                  <TextInput
                    accessibilityLabel={`New value for ${c.subject} ${c.predicate}`}
                    value={draft}
                    onChangeText={setDraft}
                    autoFocus
                    style={{
                      minHeight: 44,
                      borderWidth: 1,
                      borderColor: color.border,
                      borderRadius: radius.md,
                      color: color.text,
                      paddingHorizontal: space.sm,
                      fontSize: font.size.md,
                    }}
                  />
                  <View style={{ flexDirection: 'row', gap: space.sm }}>
                    <Button
                      label="Save"
                      disabled={busy || !draft.trim()}
                      onPress={() => void save(c)}
                    />
                    <Button variant="secondary" label="Cancel" onPress={() => setEditing(null)} />
                  </View>
                </View>
              ) : forgetting === c.fact_id ? (
                <View style={{ gap: space.xs }}>
                  <Text style={line}>Sakha will no longer know this.</Text>
                  <View style={{ flexDirection: 'row', gap: space.sm }}>
                    <Button label="Forget it" disabled={busy} onPress={() => void forget(c)} />
                    <Button
                      variant="secondary"
                      label="Keep it"
                      onPress={() => setForgetting(null)}
                    />
                  </View>
                </View>
              ) : (
                <View style={{ flexDirection: 'row', gap: space.sm }}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`Correct ${citationText(c)}`}
                    onPress={() => {
                      setDraft(c.value)
                      setEditing(c.fact_id)
                    }}
                    hitSlop={8}
                    style={{ minHeight: 44, justifyContent: 'center' }}
                  >
                    <Text style={{ color: color.accent, fontSize: font.size.md }}>Correct</Text>
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`Forget ${citationText(c)}`}
                    onPress={() => setForgetting(c.fact_id)}
                    hitSlop={8}
                    style={{ minHeight: 44, justifyContent: 'center' }}
                  >
                    <Text style={{ color: color.danger, fontSize: font.size.md }}>Forget</Text>
                  </Pressable>
                </View>
              )}
            </View>
          ))}
          {error ? (
            <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
              {error}
            </Text>
          ) : null}
          <Button variant="secondary" label="Close" onPress={onClose} />
        </ScrollView>
      </View>
    </Modal>
  )
}
