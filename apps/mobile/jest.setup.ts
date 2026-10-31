import { AppState } from 'react-native'

// React Native's own AppState mock returns `{}`; the real API returns a subscription.
jest.mocked(AppState.addEventListener).mockImplementation(() => ({ remove: jest.fn() }))

jest.mock('expo-audio', () => {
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
      metering: -20,
      url: this.uri,
    }))
  }
  return {
    AudioModule: {
      AudioRecorder: MockAudioRecorder,
    },
    RecordingPresets: {
      HIGH_QUALITY: {},
      LOW_QUALITY: {},
    },
    requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
    setAudioModeAsync: jest.fn(async () => {}),
  }
})

jest.mock('expo-speech', () => ({
  speak: jest.fn((_text: string, options?: { onStart?: () => void; onDone?: () => void }) => {
    options?.onStart?.()
  }),
  stop: jest.fn(async () => {}),
}))
