import { AppState } from 'react-native'

// React Native's own AppState mock returns `{}`; the real API returns a subscription.
jest.mocked(AppState.addEventListener).mockImplementation(() => ({ remove: jest.fn() }))

jest.mock('expo-audio', () => {
  let mockMetering = -10
  class MockAudioRecorder {
    uri = 'file:///cache/voice.ogg'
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
  // The live microphone: a test gives it buffers with `push`, as the phone would.
  type MockBuffer = { data: ArrayBuffer; sampleRate: number; channels: number; timestamp: number }
  type MockListener = (mockBuffer: MockBuffer) => void
  class MockAudioStream {
    static all: MockAudioStream[] = []
    listeners = new Set<MockListener>()
    streaming = false
    mockOptions: { sampleRate: number; channels: number; encoding: string; audioSource?: string }
    constructor(mockOptions: {
      sampleRate: number
      channels: number
      encoding: string
      audioSource?: string
    }) {
      this.mockOptions = mockOptions
      MockAudioStream.all.push(this)
    }
    addListener = jest.fn((event: string, mockListener: MockListener) => {
      if (event === 'audioStreamBuffer') this.listeners.add(mockListener)
      return { remove: () => this.listeners.delete(mockListener) }
    })
    start = jest.fn(async () => {
      this.streaming = true
    })
    stop = jest.fn(() => {
      this.streaming = false
    })
    release = jest.fn()
    push(mockBuffer: Omit<MockBuffer, 'timestamp'>) {
      for (const mockListener of this.listeners) mockListener({ ...mockBuffer, timestamp: 0 })
    }
  }
  return {
    AudioModule: {
      AudioRecorder: MockAudioRecorder,
      AudioStream: MockAudioStream,
    },
    RecordingPresets: {
      HIGH_QUALITY: {},
      LOW_QUALITY: {},
    },
    getRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
    requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
    setAudioModeAsync: jest.fn(async () => {}),
    createAudioPlayer: jest.fn((source) => {
      const listeners = new Map<string, Set<(status: unknown) => void>>()
      return {
        id: 'mock-player',
        source,
        play: jest.fn(() => {
          setTimeout(() => {
            const cbs = listeners.get('playbackStatusUpdate')
            cbs?.forEach((cb) => {
              cb({
                didJustFinish: true,
                isLoaded: true,
                playing: false,
                currentTime: 1.0,
                duration: 1.0,
              })
            })
          }, 10)
        }),
        pause: jest.fn(),
        release: jest.fn(),
        remove: jest.fn(),
        addListener: jest.fn((event: string, cb: (status: unknown) => void) => {
          if (!listeners.has(event)) listeners.set(event, new Set())
          listeners.get(event)?.add(cb)
          return {
            remove: () => listeners.get(event)?.delete(cb),
          }
        }),
      }
    }),
  }
})

jest.mock('expo-file-system', () => ({
  Paths: {
    cache: 'file:///cache',
    document: 'file:///document',
  },
  File: jest.fn().mockImplementation((_dir: unknown, name: string) => ({
    uri: `file:///cache/${name}`,
    write: jest.fn(),
    delete: jest.fn(),
  })),
  Directory: jest.fn(),
}))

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
