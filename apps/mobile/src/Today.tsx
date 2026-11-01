import {
  backLine,
  type DeviceFile,
  deletedSummary,
  documentMeta,
  eventSpan,
  type InboxEntry,
  inboxEntries,
  keepLooking,
  keptNote,
  kindLabel,
  linkName,
  type Schemas,
  UNSORTED,
  UNSORTED_NOTE,
  waitingLines,
} from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AppState,
  Pressable,
  RefreshControl,
  ScrollView,
  Switch,
  Text,
  TextInput,
  View,
} from 'react-native'
import { Button, Card, ItemRow, RitualCard } from './components'
import type { Incoming } from './incoming'
import type { Notifier } from './notifier'
import type { ItemAction, Session } from './session'
import { useTheme } from './theme'

export type TodaySession = Pick<
  Session,
  | 'today'
  | 'act'
  | 'accept'
  | 'capture'
  | 'flush'
  | 'settle'
  | 'forget'
  | 'settings'
  | 'pick'
  | 'keep'
  | 'keepLink'
  | 'documents'
  | 'deleteDocument'
  | 'shareDownload'
  | 'inbox'
  | 'later'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** Capture at the top, then the last capture, the calendar, today's rituals, and everything
 * still open. */
export function Today({
  session,
  onSignOut,
  notifier,
  incoming,
  onIncomingTaken,
  onOpen,
  onBack,
}: {
  session: TodaySession
  onSignOut: () => void
  notifier?: Notifier | undefined
  incoming?: Incoming | null
  onIncomingTaken?: () => void
  /** Goes to the tab where what waits is answered. */
  onOpen?: (tab: 'chat' | 'knowledge') => void
  onBack?: () => void
}) {
  const { color, space, font, radius } = useTheme()
  const [rituals, setRituals] = useState<Schemas['RitualOut'][]>([])
  const [items, setItems] = useState<Schemas['ItemOut'][]>([])
  const [events, setEvents] = useState<Schemas['CalendarEventOut'][]>([])
  const [docs, setDocs] = useState<Schemas['DocumentOut'][]>([])
  const [dump, setDump] = useState<Schemas['DumpOut'] | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [deleting, setDeleting] = useState<string | null>(null)
  const [downloading, setDownloading] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [kept, setKept] = useState(0) // captures on the phone, not yet sent
  const [error, setError] = useState('')
  const [file, setFile] = useState<DeviceFile | null>(null) // chosen, not yet kept
  const [mine, setMine] = useState(false)
  const [link, setLink] = useState('')
  const [waits, setWaits] = useState({ chat: '', memory: '' })
  const [entries, setEntries] = useState<InboxEntry[]>([])
  const box = useRef<TextInput>(null)

  // Shared text is someone else's words until the person reads it and presses Send: it goes
  // into the box, never straight to Sakha.
  useEffect(() => {
    if (!incoming) return
    if ('text' in incoming) {
      setText((now) => (now.trim() ? `${now.trimEnd()}\n${incoming.text}` : incoming.text))
      setNote('Shared from another app. Check it, then press Send.')
    }
    box.current?.focus()
    onIncomingTaken?.()
  }, [incoming, onIncomingTaken])

  const load = useCallback(async () => {
    // First what was written while Sakha was out of reach; it never blocks Today.
    try {
      const sent = await session.flush()
      setKept(sent.waiting)
      if (sent.refused.length) {
        const back = sent.refused.join('\n')
        setText((now) => (now.trim() ? `${now.trimEnd()}\n${back}` : back))
        setNote('Sakha could not take something you wrote earlier. It is back in the box.')
      }
    } catch {}
    try {
      const today = await session.today()
      setRituals(today.rituals)
      setItems(today.items)
      setEvents(today.events)
      setLoaded(true)
      setError('')
      // What waits is a pointer to the other tabs: Today still shows if it cannot be read.
      void session
        .inbox()
        .then((inbox) => {
          setWaits(waitingLines(inbox))
          setEntries(inboxEntries(inbox))
        })
        .catch(() => {})
      // Best effort: a refused permission or an offline phone never blocks Today.
      if (notifier) {
        void session
          .settings()
          .then((settings) => notifier.sync(settings, today.items))
          .catch(() => {})
      }
    } catch (e) {
      setError(message(e))
    }
    try {
      setDocs(await session.documents())
    } catch (e) {
      setError(message(e))
    }
  }, [session, notifier])

  // "Not now" (A-60): the card leaves this list until the next ritual, the second time
  // until the weekly review.
  const later = async (entry: InboxEntry) => {
    try {
      setNote(backLine(await session.later(entry.kind, entry.id)))
      await load()
    } catch (e) {
      setError(message(e))
    }
  }

  useEffect(() => {
    void load()
    // Back in front (from a notification's Done or Later, or the next morning): reload.
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') void load()
    })
    return () => sub.remove()
  }, [load])

  // While something is kept on the phone, try again now and then, less often as time passes.
  useEffect(() => {
    if (kept > 0) return keepLooking(load)
  }, [kept, load])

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
      const saved = await session.capture(value)
      setText('')
      if (!saved) {
        setKept((now) => now + 1)
        setNote('')
        return
      }
      setNote('')
      setDump(saved)
      setDump(await session.settle(saved))
      await load()
    } catch (e) {
      // The words stay in the box so they can be sent again.
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  const choose = async () => {
    setError('')
    try {
      setFile(await session.pick())
      setMine(false)
    } catch (e) {
      setError(message(e))
    }
  }

  const keepPage = async () => {
    const url = link.trim()
    if (!url || busy) return
    setBusy(true)
    setError('')
    setNote('')
    try {
      const stored = await session.keepLink(url)
      setLink('')
      setNote(keptNote(`the page from ${linkName(url)}`, stored))
      await load()
    } catch (e) {
      setError(message(e)) // the link stays in the box so it can be tried again
    } finally {
      setBusy(false)
    }
  }

  // The person's own document is sorted like a capture; anyone else's is only kept.
  const keep = async () => {
    if (!file || busy) return
    setBusy(true)
    setError('')
    try {
      const stored = await session.keep(file, mine)
      setNote(keptNote(file.name, stored))
      setFile(null)
      await load()
      if (stored.event_id) {
        const sorting = { id: stored.event_id, status: 'queued' as const, message: 'Got it.' }
        setDump(sorting)
        setDump(await session.settle(sorting))
        await load()
      }
    } catch (e) {
      setError(message(e)) // the file stays chosen so it can be tried again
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

  const forget = async (id: string) => {
    setError('')
    try {
      const gone = await session.forget(id)
      setDump(null)
      setNote(deletedSummary(gone))
      await load()
    } catch (e) {
      setError(message(e))
    }
  }

  const deleteDocument = async (doc: Schemas['DocumentOut']) => {
    if (deleting) return
    setDeleting(doc.id)
    setError('')
    setNote('')
    try {
      await session.deleteDocument(doc.id)
      setDocs((now) => now.filter((one) => one.id !== doc.id))
      await load()
      setNote(`Deleted ${doc.name}.`)
    } catch (e) {
      setError(message(e))
    } finally {
      setDeleting(null)
    }
  }

  const downloadDocument = async (doc: Schemas['DocumentOut']) => {
    if (downloading) return
    setDownloading(doc.id)
    setError('')
    try {
      await session.shareDownload(
        `/v1/documents/${encodeURIComponent(doc.id)}/file`,
        doc.name,
        doc.mime,
      )
    } catch (e) {
      setError(message(e))
    } finally {
      setDownloading(null)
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
    <View style={{ flex: 1, backgroundColor: color.bg }}>
      <View
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          paddingHorizontal: space.lg,
          paddingTop: space.md,
          paddingBottom: space.sm,
          borderBottomWidth: 1,
          borderBottomColor: color.border,
          gap: space.md,
        }}
      >
        {onBack ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Back to chat"
            onPress={onBack}
            style={{
              width: 36,
              height: 36,
              borderRadius: radius.md,
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: color.surfaceMuted,
            }}
          >
            <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}>←</Text>
          </Pressable>
        ) : null}
        <Text
          accessibilityRole="header"
          style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}
        >
          Today
        </Text>
      </View>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ padding: space.xl, gap: space.lg }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} />}
      >
        {waits.chat || waits.memory ? (
          <Card accent title="Needs you">
            {waits.chat ? (
              <>
                <Text style={{ color: color.text, fontSize: font.size.md }}>{waits.chat}</Text>
                <Button
                  variant="secondary"
                  label="Answer in Chat"
                  onPress={() => onOpen?.('chat')}
                />
              </>
            ) : null}
            {waits.memory ? (
              <>
                <Text style={{ color: color.text, fontSize: font.size.md }}>{waits.memory}</Text>
                <Button
                  variant="secondary"
                  label="Check in Knowledge"
                  onPress={() => onOpen?.('knowledge')}
                />
              </>
            ) : null}
            {entries.map((entry) => (
              <View
                key={entry.id}
                style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}
              >
                <View style={{ flex: 1 }}>
                  <Text style={{ color: color.text, fontSize: font.size.md }}>{entry.text}</Text>
                  <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                    {entry.outcome}
                  </Text>
                </View>
                <Button
                  variant="quiet"
                  label="Not now"
                  accessibilityLabel={`Not now: ${entry.text}`}
                  onPress={() => void later(entry)}
                />
              </View>
            ))}
          </Card>
        ) : null}
        <TextInput
          ref={box}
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
        {file ? (
          <Card
            title="Keep this file?"
            actions={
              <>
                <Button
                  label={busy ? 'Keeping' : 'Keep'}
                  disabled={busy}
                  onPress={() => void keep()}
                />
                <Button
                  variant="quiet"
                  label="Not now"
                  accessibilityLabel={`Not now: ${file.name}`}
                  onPress={() => setFile(null)}
                />
              </>
            }
          >
            <Text style={{ color: color.text, fontSize: font.size.md }}>{file.name}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.md }}>
              <Switch accessibilityLabel="I wrote this" value={mine} onValueChange={setMine} />
              <Text style={{ color: color.text, fontSize: font.size.md, flex: 1 }}>
                I wrote this. Sakha sorts your own words; anyone else's it only reads when you ask.
              </Text>
            </View>
          </Card>
        ) : (
          <Button variant="secondary" label="Add a file" onPress={() => void choose()} />
        )}
        <TextInput
          accessibilityLabel="A link to keep"
          placeholder="Or paste a link to a page"
          placeholderTextColor={color.textMuted}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          value={link}
          onChangeText={setLink}
          style={{
            color: color.text,
            fontSize: font.size.md,
            borderColor: color.border,
            borderWidth: 1,
            borderRadius: radius.md,
            padding: space.md,
            minHeight: 48,
          }}
        />
        <Button
          variant="secondary"
          label={busy && link.trim() ? 'Keeping' : 'Keep the page'}
          accessibilityLabel="Keep the page"
          disabled={busy || !link.trim()}
          onPress={() => void keepPage()}
        />
        {kept ? (
          <Text
            accessibilityLiveRegion="polite"
            style={{ color: color.text, fontSize: font.size.md }}
          >
            {kept === 1
              ? '1 capture is kept on this phone. Sakha gets it when it can be reached.'
              : `${kept} captures are kept on this phone. Sakha gets them when it can be reached.`}
          </Text>
        ) : null}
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
        {dump ? (
          <Card
            // Still queued once the screen has stopped looking is not "Sorting" for good.
            title={dump.status !== 'queued' ? 'Last capture' : busy ? 'Sorting' : UNSORTED}
            actions={
              dump.status === 'queued' ? null : (
                <Button
                  variant="secondary"
                  label="Delete what I said"
                  onPress={() => void forget(dump.id)}
                />
              )
            }
          >
            <Text
              accessibilityLiveRegion="polite"
              style={{
                color: dump.status === 'paused' ? color.danger : color.text,
                fontSize: font.size.md,
              }}
            >
              {dump.message}
            </Text>
            {dump.status === 'queued' && !busy ? (
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                {UNSORTED_NOTE}
              </Text>
            ) : null}
            {dump.items?.map((item) => (
              <Text key={item.id} style={{ color: color.text, fontSize: font.size.md }}>
                <Text style={{ color: color.accent, fontWeight: '600' }}>
                  {kindLabel(item.kind)}
                </Text>{' '}
                {item.title}
              </Text>
            ))}
          </Card>
        ) : null}
        {events.length ? (
          <Card title="Calendar">
            {events.map((e) => (
              <Text
                key={`${e.start}-${e.title}`}
                style={{ color: color.text, fontSize: font.size.md }}
              >
                <Text style={{ color: color.textMuted }}>{eventSpan(e)} </Text>
                {e.title}
                {e.location ? (
                  <Text style={{ color: color.textMuted }}> ({e.location})</Text>
                ) : null}
              </Text>
            ))}
          </Card>
        ) : null}
        {rituals.map((r) => (
          <RitualCard key={r.id} ritual={r} onAccept={() => void accept(r.id)} />
        ))}
        {docs.length ? (
          <Card title="Files">
            {docs.map((doc) => (
              <View
                key={doc.id}
                style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}
              >
                <View style={{ flex: 1 }}>
                  <Text style={{ color: color.text, fontSize: font.size.md }}>{doc.name}</Text>
                  <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                    {documentMeta(doc)}
                  </Text>
                </View>
                <View style={{ gap: space.sm }}>
                  <Button
                    variant="secondary"
                    label={downloading === doc.id ? 'Downloading' : 'Download'}
                    accessibilityLabel={`Download ${doc.name}`}
                    disabled={downloading !== null}
                    onPress={() => void downloadDocument(doc)}
                  />
                  <Button
                    variant="quiet"
                    label="Delete"
                    accessibilityLabel={`Delete ${doc.name}`}
                    disabled={deleting !== null}
                    onPress={() => void deleteDocument(doc)}
                  />
                </View>
              </View>
            ))}
          </Card>
        ) : null}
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
    </View>
  )
}
