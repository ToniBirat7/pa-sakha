import { type DeviceFile, documentMeta, keptNote, linkName, type Schemas } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useState } from 'react'
import { Pressable, RefreshControl, ScrollView, Switch, Text, TextInput, View } from 'react-native'
import { Button, Card } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

export type DocumentsSession = Pick<
  Session,
  'documents' | 'deleteDocument' | 'shareDownload' | 'pick' | 'keep' | 'keepLink'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

export function Documents({ session, onBack }: { session: DocumentsSession; onBack: () => void }) {
  const { color, font, radius, space } = useTheme()
  const [docs, setDocs] = useState<Schemas['DocumentOut'][]>([])
  const [loaded, setLoaded] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [file, setFile] = useState<DeviceFile | null>(null)
  const [mine, setMine] = useState(false)
  const [link, setLink] = useState('')
  const [deleting, setDeleting] = useState<string | null>(null)
  const [downloading, setDownloading] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setDocs(await session.documents())
      setError('')
      setLoaded(true)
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

  const choose = async () => {
    setError('')
    try {
      setFile(await session.pick())
      setMine(false)
    } catch (e) {
      setError(message(e))
    }
  }

  const keep = async () => {
    if (!file || busy) return
    setBusy(true)
    setError('')
    try {
      const stored = await session.keep(file, mine)
      setNote(keptNote(file.name, stored))
      setFile(null)
      await load()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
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
      setError(message(e))
    } finally {
      setBusy(false)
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
        <Text style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}>
          Documents
        </Text>
      </View>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ padding: space.xl, gap: space.lg }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} />}
      >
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
                I wrote this. Sakha sorts your own words; anyone else&apos;s it only reads when you
                ask.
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
        ) : loaded ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.md }}>
            No documents kept yet. Add a file or link above to keep it in Sakha.
          </Text>
        ) : null}
      </ScrollView>
    </View>
  )
}
