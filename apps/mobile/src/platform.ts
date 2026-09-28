import * as Crypto from 'expo-crypto'
import * as SecureStore from 'expo-secure-store'
import * as WebBrowser from 'expo-web-browser'
import type { Platform } from './session'

// The device side of a session: Android Keystore-backed storage, a Custom Tab for sign-in.
export const devicePlatform: Platform = {
  vault: {
    get: (key) => SecureStore.getItemAsync(key),
    set: (key, value) => SecureStore.setItemAsync(key, value),
    remove: (key) => SecureStore.deleteItemAsync(key),
  },
  browse: async (url, redirect) => {
    const result = await WebBrowser.openAuthSessionAsync(url, redirect)
    return result.type === 'success' ? result.url : null
  },
  randomBytes: (count) => Crypto.getRandomBytes(count),
  sha256: async (text) =>
    new Uint8Array(
      await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, new TextEncoder().encode(text)),
    ),
  timezone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
}

/** The API. Phones and emulators reach this machine's port through `adb reverse`, so
 * 127.0.0.1 works on both; set EXPO_PUBLIC_PA_SAKHA_API when Metro starts to change it. */
export const API_URL = process.env.EXPO_PUBLIC_PA_SAKHA_API ?? 'http://127.0.0.1:8000'
