import { DOCUMENT_MIME_TYPES } from '@pa-sakha/ts-core'
import { fetch as streamingFetch } from 'expo/fetch'
import * as Crypto from 'expo-crypto'
import * as DocumentPicker from 'expo-document-picker'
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
  openBrowser: async (url) => {
    await WebBrowser.openBrowserAsync(url)
  },
  browserOrigin: process.env.EXPO_PUBLIC_PA_SAKHA_WEB ?? 'http://localhost:5173',
  randomBytes: (count) => Crypto.getRandomBytes(count),
  sha256: async (text) =>
    new Uint8Array(
      await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, new TextEncoder().encode(text)),
    ),
  timezone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
  streams: (request) => streamingFetch(request) as unknown as Promise<Response>,
  pickFile: async () => {
    // A copy in the app's cache: the upload reads it without a lasting grant on the original.
    const picked = await DocumentPicker.getDocumentAsync({
      type: DOCUMENT_MIME_TYPES,
      copyToCacheDirectory: true,
    })
    const file = picked.canceled ? undefined : picked.assets[0]
    if (!file) return null
    return { uri: file.uri, name: file.name, type: file.mimeType ?? 'application/octet-stream' }
  },
}

/** The API. Phones and emulators reach this machine's port through `adb reverse`, so
 * 127.0.0.1 works on both; set EXPO_PUBLIC_PA_SAKHA_API when Metro starts to change it. */
export const API_URL = process.env.EXPO_PUBLIC_PA_SAKHA_API ?? 'http://127.0.0.1:8000'
