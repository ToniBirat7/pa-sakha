import { AppState } from 'react-native'

// React Native's own AppState mock returns `{}`; the real API returns a subscription.
jest.mocked(AppState.addEventListener).mockImplementation(() => ({ remove: jest.fn() }))

jest.mock('expo-audio', () => {
  let mockMetering = -10
  class MockAudioRecorder {
    uri = 'file:///cache/voice.m4a'
    isRecording = false
    prepareToRecordAsync = jest.fn(async () => {})
    record = jest.fn(() => {
      this.isRecording = true
    })
    stop = jest.fn(async () => {
      this.isRecording = false
    })
    getStatus = jest.fn(() => ({
      isRecording: this.isRecording,
      metering: mockMetering,
      url: this.uri,
    }))
    static setMockMetering(db: number) {
      mockMetering = db
    }
  }
  return {
    AudioModule: {
      AudioRecorder: MockAudioRecorder,
    },
    RecordingPresets: {
      HIGH_QUALITY: {},
      LOW_QUALITY: {},
    },
    getRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
    requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
    setAudioModeAsync: jest.fn(async () => {}),
  }
})

jest.mock('expo-speech', () => ({
  VoiceQuality: {
    Default: 'Default',
    Enhanced: 'Enhanced',
  },
  getAvailableVoicesAsync: jest.fn(async () => [
    {
      identifier: 'en-us-x-sfg-network',
      name: 'English Network',
      quality: 'Default',
      language: 'en-US',
    },
    {
      identifier: 'en-us-x-sfg-local',
      name: 'English Local',
      quality: 'Default',
      language: 'en-US',
    },
    {
      identifier: 'ne-np-x-nep-local',
      name: 'Nepali Local',
      quality: 'Default',
      language: 'ne-NP',
    },
  ]),
  speak: jest.fn(
    (
      text: string,
      options?: {
        onStart?: () => void
        onBoundary?: (ev: { charIndex: number; charLength: number }) => void
        onDone?: () => void
      },
    ) => {
      options?.onStart?.()
      const space = text.indexOf(' ')
      options?.onBoundary?.({ charIndex: 0, charLength: space > 0 ? space : text.length })
    },
  ),
  stop: jest.fn(async () => {}),
}))

const mockSecureStoreMap = new Map<string, string>()
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (key: string) => mockSecureStoreMap.get(key) ?? null),
  setItemAsync: jest.fn(async (key: string, value: string) => {
    mockSecureStoreMap.set(key, value)
  }),
  deleteItemAsync: jest.fn(async (key: string) => {
    mockSecureStoreMap.delete(key)
  }),
}))

jest.mock('react-native-safe-area-context', () => {
  const React = require('react')
  const { View } = require('react-native')
  const inset = { top: 0, right: 0, bottom: 0, left: 0 }
  return {
    SafeAreaProvider: jest.fn(({ children }: { children?: unknown }) => children),
    SafeAreaConsumer: jest.fn(({ children }: { children: (i: typeof inset) => unknown }) =>
      children(inset),
    ),
    useSafeAreaInsets: jest.fn(() => inset),
    useSafeAreaFrame: jest.fn(() => ({ x: 0, y: 0, width: 390, height: 844 })),
    SafeAreaView: jest.fn(({ children, ...props }: { children?: unknown }) =>
      React.createElement(View, props, children),
    ),
  }
})
