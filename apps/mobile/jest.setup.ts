import { AppState } from 'react-native'

// React Native's own AppState mock returns `{}`; the real API returns a subscription.
jest.mocked(AppState.addEventListener).mockImplementation(() => ({ remove: jest.fn() }))
