import { useEffect, useState } from 'react'
import { Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { Icon, type IconName } from './Icon'
import { devicePlatform } from './platform'
import { useTheme } from './theme'

export type NavDestination =
  | 'chat'
  | 'today'
  | 'knowledge'
  | 'documents'
  | 'connections'
  | 'settings'

type PlaceItem = {
  key: NavDestination
  label: string
  icon: IconName
}

const PLACES: readonly PlaceItem[] = [
  { key: 'chat', label: 'Chat', icon: 'message' },
  { key: 'today', label: 'Today', icon: 'calendar' },
  { key: 'knowledge', label: 'Knowledge', icon: 'book' },
  { key: 'documents', label: 'Documents', icon: 'file' },
  { key: 'connections', label: 'Connections', icon: 'link' },
]

export function Drawer({
  visible,
  current,
  userName: initialUserName,
  onClose,
  onSelect,
}: {
  visible: boolean
  current: NavDestination
  userName?: string
  onClose: () => void
  onSelect: (destination: NavDestination, query?: string) => void
}) {
  const { color, font, radius, space } = useTheme()
  let insets = { top: 0, bottom: 0, left: 0, right: 0 }
  try {
    insets = useSafeAreaInsets()
  } catch {}
  const [query, setQuery] = useState('')
  const [userName, setUserName] = useState<string | undefined>(initialUserName)

  useEffect(() => {
    if (initialUserName) {
      setUserName(initialUserName)
      return
    }
    let mounted = true
    devicePlatform.vault
      .get('user_name')
      .then((saved) => {
        if (mounted && saved?.trim()) setUserName(saved.trim())
      })
      .catch(() => {})
    return () => {
      mounted = false
    }
  }, [initialUserName])

  if (!visible) return null

  const search = () => {
    const text = query.trim()
    if (!text) return
    onSelect('knowledge', text)
    onClose()
  }

  const displayName = userName?.trim() || 'Account'
  const initial = displayName.charAt(0).toUpperCase()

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
              paddingTop: Math.max(insets.top + space.md, space.xl),
              paddingBottom: Math.max(insets.bottom + space.md, space.lg),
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
              gap: space.xs,
            }}
          >
            <Icon name="search" size={18} color={color.textMuted} />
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
                  <Icon
                    name={place.icon}
                    size={22}
                    color={selected ? color.accent : color.textMuted}
                  />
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

          {/* Account Row at Bottom */}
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
                  {initial}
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
                  {displayName}
                </Text>
                {userName ? (
                  <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>Account</Text>
                ) : null}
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
              <Icon name="settings" size={20} color={color.text} />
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
