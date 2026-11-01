import { useState } from 'react'
import { Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
import { useTheme } from './theme'

export type NavDestination =
  | 'chat'
  | 'today'
  | 'knowledge'
  | 'documents'
  | 'connections'
  | 'settings'

const PLACES = [
  { key: 'chat', label: 'Chat', icon: '💬' },
  { key: 'today', label: 'Today', icon: '📅' },
  { key: 'knowledge', label: 'Knowledge', icon: '🧠' },
  { key: 'documents', label: 'Documents', icon: '📄' },
  { key: 'connections', label: 'Connections', icon: '🔗' },
] as const

export function Drawer({
  visible,
  current,
  onClose,
  onSelect,
}: {
  visible: boolean
  current: NavDestination
  onClose: () => void
  onSelect: (destination: NavDestination, query?: string) => void
}) {
  const { color, font, radius, space } = useTheme()
  const [query, setQuery] = useState('')

  if (!visible) return null

  const search = () => {
    const text = query.trim()
    if (!text) return
    onSelect('knowledge', text)
    onClose()
  }

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.overlay}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Close menu"
          style={StyleSheet.absoluteFill}
          onPress={onClose}
        />
        <View
          style={[
            styles.drawer,
            {
              backgroundColor: color.surface,
              borderColor: color.border,
              paddingTop: space.xl,
              paddingBottom: space.lg,
              paddingHorizontal: space.lg,
              gap: space.md,
            },
          ]}
        >
          {/* Top Search Input */}
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              backgroundColor: color.surfaceMuted,
              borderRadius: radius.pill,
              paddingHorizontal: space.md,
              borderWidth: 1,
              borderColor: color.border,
            }}
          >
            <Text style={{ color: color.textMuted, fontSize: font.size.md, marginRight: space.xs }}>
              🔍
            </Text>
            <TextInput
              accessibilityLabel="Search knowledge"
              placeholder="Search knowledge..."
              placeholderTextColor={color.textMuted}
              value={query}
              onChangeText={setQuery}
              onSubmitEditing={search}
              returnKeyType="search"
              style={{
                flex: 1,
                minHeight: 44,
                color: color.text,
                fontSize: font.size.md,
              }}
            />
          </View>

          {/* Places */}
          <View style={{ gap: space.xs, marginTop: space.sm }}>
            {PLACES.map((place) => {
              const selected = current === place.key
              return (
                <Pressable
                  key={place.key}
                  accessibilityRole="button"
                  accessibilityLabel={place.label}
                  accessibilityState={{ selected }}
                  onPress={() => {
                    onSelect(place.key)
                    onClose()
                  }}
                  style={{
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: space.md,
                    paddingVertical: space.md,
                    paddingHorizontal: space.md,
                    borderRadius: radius.md,
                    backgroundColor: selected ? color.surfaceMuted : 'transparent',
                  }}
                >
                  <Text style={{ fontSize: font.size.lg }}>{place.icon}</Text>
                  <Text
                    style={{
                      color: selected ? color.accent : color.text,
                      fontSize: font.size.md,
                      fontWeight: selected ? '700' : '500',
                    }}
                  >
                    {place.label}
                  </Text>
                </Pressable>
              )
            })}
          </View>

          <View style={{ flex: 1 }} />

          {/* Gemini-style Account Row at Bottom */}
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'space-between',
              borderTopWidth: 1,
              borderTopColor: color.border,
              paddingTop: space.md,
            }}
          >
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Account and settings"
              onPress={() => {
                onSelect('settings')
                onClose()
              }}
              style={{
                flexDirection: 'row',
                alignItems: 'center',
                gap: space.md,
                flex: 1,
              }}
            >
              <View
                style={{
                  width: 36,
                  height: 36,
                  borderRadius: radius.pill,
                  backgroundColor: color.accentFill,
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Text
                  style={{
                    color: color.accentText,
                    fontSize: font.size.md,
                    fontWeight: '700',
                  }}
                >
                  S
                </Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text
                  style={{
                    color: color.text,
                    fontSize: font.size.md,
                    fontWeight: '600',
                  }}
                >
                  Sakha
                </Text>
                <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>Account</Text>
              </View>
            </Pressable>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Settings"
              onPress={() => {
                onSelect('settings')
                onClose()
              }}
              style={{
                width: 40,
                height: 40,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
                backgroundColor: color.surfaceMuted,
              }}
            >
              <Text
                style={{
                  color: color.text,
                  fontSize: font.size.lg,
                  fontWeight: '600',
                }}
              >
                ⚙
              </Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  )
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.45)',
    flexDirection: 'row',
  },
  drawer: {
    width: '80%',
    maxWidth: 320,
    height: '100%',
    borderRightWidth: 1,
  },
})
