import { type Block, type Inline, readReply } from '@pa-sakha/ts-core'
import { memo, type ReactNode, useMemo, useState } from 'react'
import {
  Clipboard,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { Button } from './components'
import { useTheme } from './theme'

type Theme = ReturnType<typeof useTheme>
type OnLink = (href: string) => void

/** A reply drawn from Sakha's own tree, as the web's ReplyText (report 44): one native text
 * per paragraph so Devanagari shapes as one run, tables and code scrolling sideways, never a
 * picture. A tapped link goes to `onLink`, which shows the screen's one `LinkSheet`: a reply
 * being written is replaced when it is stored, and a sheet of its own would close with it. */
export function ReplyText({
  text,
  final = true,
  onLink,
}: {
  text: string
  final?: boolean
  onLink: OnLink
}) {
  const theme = useTheme()
  const blocks = useMemo(() => readReply(text, final), [text, final])
  return (
    <View style={{ gap: theme.space.sm }}>
      {blocks.map((block, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: blocks only grow at the end
        <Drawn key={i} block={block} theme={theme} onLink={onLink} />
      ))}
    </View>
  )
}

const Drawn = memo(
  function Drawn({ block, theme, onLink }: { block: Block; theme: Theme; onLink: OnLink }) {
    return <BlockView block={block} theme={theme} onLink={onLink} />
  },
  (a, b) => a.block.source === b.block.source && a.theme.color === b.theme.color,
)

function BlockView({
  block,
  theme,
  onLink,
}: {
  block: Block
  theme: Theme
  onLink: OnLink
}): ReactNode {
  const { color, font, space, radius } = theme
  const body = {
    color: color.text,
    fontSize: font.size.md,
    lineHeight: font.size.md * font.lineHeight,
  }
  const nested = (children: Block[]) =>
    children.map((b, i) => (
      // biome-ignore lint/suspicious/noArrayIndexKey: nested blocks have no other identity
      <BlockView key={i} block={b} theme={theme} onLink={onLink} />
    ))
  switch (block.type) {
    case 'paragraph':
      return (
        <Text selectable style={body}>
          {inlines(block.children, theme, onLink)}
        </Text>
      )
    case 'heading': {
      const size =
        block.level === 1 ? font.size.xl : block.level === 2 ? font.size.lg : font.size.md
      return (
        <Text
          role="heading"
          selectable
          style={{ color: color.text, fontSize: size, lineHeight: size * 1.35, fontWeight: '700' }}
        >
          {inlines(block.children, theme, onLink)}
        </Text>
      )
    }
    case 'list':
      return (
        <View role="list" style={{ gap: space.xs }}>
          {block.items.map((item, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: a list's items have no other identity
            <View key={i} role="listitem" style={{ flexDirection: 'row', gap: space.sm }}>
              <Text style={{ ...body, minWidth: space.lg, color: color.textMuted }}>
                {block.ordered ? `${block.start + i}.` : '•'}
              </Text>
              <View style={{ flex: 1, gap: space.xs }}>{nested(item)}</View>
            </View>
          ))}
        </View>
      )
    case 'quote':
      return (
        <View
          style={{
            borderLeftWidth: 3,
            borderLeftColor: color.accentFill,
            paddingLeft: space.md,
            gap: space.xs,
          }}
        >
          {nested(block.children)}
        </View>
      )
    case 'code':
      return (
        <View
          style={{
            borderWidth: 1,
            borderColor: color.border,
            borderRadius: radius.md,
            overflow: 'hidden',
          }}
        >
          <View
            style={{
              flexDirection: 'row',
              justifyContent: 'space-between',
              alignItems: 'center',
              backgroundColor: color.surfaceMuted,
              paddingHorizontal: space.md,
              paddingVertical: space.xs,
            }}
          >
            <Text
              style={{ color: color.textMuted, fontFamily: 'monospace', fontSize: font.size.sm }}
            >
              {block.language || 'Code'}
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Copy code"
              onPress={() => Clipboard.setString(block.text)}
              style={{
                minHeight: 44,
                minWidth: 44,
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Text style={{ color: color.accent, fontSize: font.size.sm }}>Copy</Text>
            </Pressable>
          </View>
          <ScrollView horizontal contentContainerStyle={{ padding: space.md }}>
            <Text selectable style={{ ...body, fontFamily: 'monospace', fontSize: font.size.sm }}>
              {block.text}
            </Text>
          </ScrollView>
        </View>
      )
    case 'table': {
      const cell = (content: Inline[], i: number, head: boolean) => (
        <Text
          key={i}
          style={{
            ...body,
            fontWeight: head ? '600' : undefined,
            minWidth: 88,
            paddingHorizontal: space.md,
            paddingVertical: space.xs,
            textAlign: block.align[i] ?? 'left',
          }}
        >
          {inlines(content, theme, onLink)}
        </Text>
      )
      return (
        <ScrollView
          horizontal
          accessibilityLabel="Table"
          style={{ borderWidth: 1, borderColor: color.border, borderRadius: radius.md }}
        >
          <View>
            <View style={{ flexDirection: 'row', backgroundColor: color.surfaceMuted }}>
              {block.header.map((c, i) => cell(c, i, true))}
            </View>
            {block.rows.map((row, r) => (
              <View
                // biome-ignore lint/suspicious/noArrayIndexKey: rows have no other identity
                key={r}
                style={{ flexDirection: 'row', borderTopWidth: 1, borderTopColor: color.border }}
              >
                {row.map((c, i) => cell(c, i, false))}
              </View>
            ))}
          </View>
        </ScrollView>
      )
    }
    case 'rule':
      return <View style={{ height: 1, backgroundColor: color.border }} />
  }
}

function inlines(children: Inline[], theme: Theme, onLink: OnLink): ReactNode {
  return children.map((child, i) => inline(child, i, theme, onLink))
}

function inline(child: Inline, key: number, theme: Theme, onLink: OnLink): ReactNode {
  const { color, font } = theme
  switch (child.type) {
    case 'text':
      return child.text
    case 'strong':
      return (
        <Text key={key} style={{ fontWeight: '700' }}>
          {inlines(child.children, theme, onLink)}
        </Text>
      )
    case 'emphasis':
      return (
        <Text key={key} style={{ fontStyle: 'italic' }}>
          {inlines(child.children, theme, onLink)}
        </Text>
      )
    case 'delete':
      return (
        <Text key={key} style={{ textDecorationLine: 'line-through' }}>
          {inlines(child.children, theme, onLink)}
        </Text>
      )
    case 'code':
      return (
        <Text
          key={key}
          style={{
            fontFamily: 'monospace',
            backgroundColor: color.surfaceMuted,
            fontSize: font.size.sm,
          }}
        >
          {child.text}
        </Text>
      )
    case 'break':
      return '\n'
    case 'link':
      return (
        <Text
          key={key}
          role="link"
          accessibilityHint={`Opens ${child.host} after asking`}
          onPress={() => onLink(child.href)}
          style={{ color: color.accent, textDecorationLine: 'underline' }}
        >
          {inlines(child.children, theme, onLink)}
          <Text
            style={{ color: color.textMuted, textDecorationLine: 'none', fontSize: font.size.sm }}
          >
            {` (${child.host})`}
          </Text>
        </Text>
      )
  }
}

/** Where a link goes, in full, before anything opens. */
export function LinkSheet({ href, onClose }: { href: string | null; onClose: () => void }) {
  const { color, space, radius, font } = useTheme()
  const insets = useSafeAreaInsets()
  const [copied, setCopied] = useState(false)
  return (
    <Modal visible={href !== null} transparent animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: '#0008' }}>
        {/* The dimmed page behind, beside the sheet and not around it: wrapped round the sheet,
            a screen reader took the sheet's buttons as one with it. */}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Stay here"
          onPress={onClose}
          style={StyleSheet.absoluteFill}
        />
        <View
          style={{
            backgroundColor: color.surface,
            borderTopLeftRadius: radius.lg,
            borderTopRightRadius: radius.lg,
            padding: space.lg,
            paddingBottom: insets.bottom + space.lg,
            gap: space.md,
          }}
        >
          <Text
            role="heading"
            style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
          >
            Open this link?
          </Text>
          <Text
            selectable
            style={{ color: color.text, fontFamily: 'monospace', fontSize: font.size.sm }}
          >
            {href}
          </Text>
          <View style={{ flexDirection: 'row', gap: space.sm, justifyContent: 'flex-end' }}>
            <Button label="Stay here" variant="quiet" onPress={onClose} />
            <Button
              label={copied ? 'Copied' : 'Copy'}
              variant="secondary"
              onPress={() => {
                if (!href) return
                Clipboard.setString(href)
                setCopied(true)
              }}
            />
            <Button
              label="Open"
              onPress={() => {
                if (href) void Linking.openURL(href)
                setCopied(false)
                onClose()
              }}
            />
          </View>
        </View>
      </View>
    </Modal>
  )
}
