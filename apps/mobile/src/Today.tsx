import type { Schemas } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useState } from 'react'
import { RefreshControl, ScrollView, Text, TextInput } from 'react-native'
import { Button, Card, ItemRow, RitualCard } from './components'
import type { ItemAction, Session } from './session'
import { useTheme } from './theme'

export type TodaySession = Pick<Session, 'today' | 'act' | 'accept' | 'capture' | 'settle'>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** Capture at the top, then today's rituals, then everything still open. */
export function Today({ session, onSignOut }: { session: TodaySession; onSignOut: () => void }) {
  const { color, space, font, radius } = useTheme()
  const [rituals, setRituals] = useState<Schemas['RitualOut'][]>([])
  const [items, setItems] = useState<Schemas['ItemOut'][]>([])
  const [loaded, setLoaded] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const today = await session.today()
      setRituals(today.rituals)
      setItems(today.items)
      setLoaded(true)
      setError('')
    } catch (e) {
      setError(message(e))
    }
  }, [session])

  useEffect(() => {
    void load()
  }, [load])

  const refresh = async () => {
    setRefreshing(true)
    await load()
    setRefreshing(false)
  }

  const send = async () => {
    const value = text.trim()
    if (!value || busy) return
    setBusy(true)
    setError('')
    try {
      const dump = await session.capture(value)
      setText('')
      setNote(dump.message)
      setNote((await session.settle(dump)).message)
      await load()
    } catch (e) {
      // The words stay in the box so they can be sent again.
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  // The row leaves at once and comes back where it was if Sakha refuses.
  const act = async (item: Schemas['ItemOut'], action: ItemAction) => {
    const index = items.findIndex((i) => i.id === item.id)
    setItems((now) => now.filter((i) => i.id !== item.id))
    setError('')
    try {
      await session.act(item.id, action)
      void load()
    } catch (e) {
      setItems((now) => [...now.slice(0, index), item, ...now.slice(index)])
      setError(message(e))
    }
  }

  const accept = async (id: string) => {
    try {
      await session.accept(id)
      await load()
    } catch (e) {
      setError(message(e))
    }
  }

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: color.bg }}
      contentContainerStyle={{ padding: space.xl, gap: space.lg }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} />}
    >
      <Text
        accessibilityRole="header"
        style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}
      >
        Today
      </Text>
      <TextInput
        accessibilityLabel="Capture"
        multiline
        placeholder="Dump anything: tasks, promises, ideas..."
        placeholderTextColor={color.textMuted}
        style={{
          minHeight: 96,
          borderWidth: 1,
          borderColor: color.border,
          borderRadius: radius.md,
          backgroundColor: color.surface,
          color: color.text,
          padding: space.md,
          fontSize: font.size.md,
          textAlignVertical: 'top',
        }}
        value={text}
        onChangeText={setText}
      />
      <Button
        label={busy ? 'Saving' : 'Send'}
        disabled={busy || !text.trim()}
        onPress={() => void send()}
      />
      {note ? (
        <Text
          accessibilityLiveRegion="polite"
          style={{ color: color.text, fontSize: font.size.md }}
        >
          {note}
        </Text>
      ) : null}
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
      {rituals.map((r) => (
        <RitualCard key={r.id} ritual={r} onAccept={() => void accept(r.id)} />
      ))}
      <Card title="Open">
        {items.length ? (
          items.map((item) => (
            <ItemRow
              key={item.id}
              item={item}
              onDone={() => void act(item, 'done')}
              {...(item.kind === 'note' ? {} : { onSnooze: () => void act(item, 'snooze') })}
              onDrop={() => void act(item, 'drop')}
            />
          ))
        ) : (
          <Text style={{ color: color.textMuted, fontSize: font.size.md }}>
            {loaded ? "Nothing open. Say what's on your mind above." : 'Loading'}
          </Text>
        )}
      </Card>
      <Button variant="quiet" label="Sign out" onPress={onSignOut} />
    </ScrollView>
  )
}
