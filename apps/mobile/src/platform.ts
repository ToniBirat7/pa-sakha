import { clientId, DOCUMENT_MIME_TYPES } from '@pa-sakha/ts-core'
import { fetch as streamingFetch } from 'expo/fetch'
import * as Crypto from 'expo-crypto'
import * as SecureStore from 'expo-secure-store'
import type { Platform } from './session'

let FileSystem: typeof import('expo-file-system') | null = null
try {
  FileSystem = require('expo-file-system')
} catch {
  FileSystem = null
}

let Sharing: typeof import('expo-sharing') | null = null
try {
  Sharing = require('expo-sharing')
} catch {
  Sharing = null
}

let WebBrowser: typeof import('expo-web-browser') | null = null
try {
  WebBrowser = require('expo-web-browser')
} catch {
  WebBrowser = null
}

// React Native's WebSocket takes the upgrade's headers as a third argument; the browser's has none.
type NativeSocket = new (
  url: string,
  protocols: null,
  options: { headers: Record<string, string> },
) => WebSocket

// The device side of a session: Android Keystore-backed storage, a Custom Tab for sign-in.
const downloads = () =>
  FileSystem ? new FileSystem.Directory(FileSystem.Paths.cache, 'downloads') : null

export const devicePlatform: Platform = {
  vault: {
    get: (key) => SecureStore.getItemAsync(key),
    set: (key, value) => SecureStore.setItemAsync(key, value),
    remove: (key) => SecureStore.deleteItemAsync(key),
  },
  browse: async (url, redirect) => {
    if (!WebBrowser) return null
    const result = await WebBrowser.openAuthSessionAsync(url, redirect)
    return result.type === 'success' ? result.url : null
  },
  randomBytes: (count) => Crypto.getRandomBytes(count),
  sha256: async (text) =>
    new Uint8Array(
      await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, new TextEncoder().encode(text)),
    ),
  timezone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
  streams: (request) => streamingFetch(request) as unknown as Promise<Response>,
  pickFile: async () => {
    // A copy in the app's cache: the upload reads it without a lasting grant on the original.
    try {
      const DocumentPicker = await import('expo-document-picker')
      const picked = await DocumentPicker.getDocumentAsync({
        type: DOCUMENT_MIME_TYPES,
        copyToCacheDirectory: true,
      })
      const file = picked.canceled ? undefined : picked.assets[0]
      if (!file) return null
      return { uri: file.uri, name: file.name, type: file.mimeType ?? 'application/octet-stream' }
    } catch {
      return null
    }
  },
  saveDownload: async (response, name) => {
    if (!FileSystem) throw new Error('File system not available.')
    const base = downloads()
    if (!base) throw new Error('Downloads directory not available.')
    const directory = new FileSystem.Directory(base, clientId())
    directory.create({ intermediates: true })
    try {
      const safeName = name.split(/[\\/]/).at(-1)
      const file = new FileSystem.File(
        directory,
        safeName && safeName !== '.' && safeName !== '..' ? safeName : 'download',
      )
      file.create()
      if (!response.body) throw new Error('The download had no body.')
      await response.body.pipeTo(file.writableStream())
      return file.uri
    } catch (error) {
      directory.delete()
      throw error
    }
  },
  shareFile: (uri, mime) =>
    Sharing ? Sharing.shareAsync(uri, { mimeType: mime }) : Promise.resolve(),
  readFile: (uri) =>
    FileSystem ? new FileSystem.File(uri).bytes() : Promise.resolve(new Uint8Array()),
  clearDownloads: async () => {
    const directory = downloads()
    if (directory?.exists) directory.delete()
  },
  socket: (url, headers) => new (WebSocket as unknown as NativeSocket)(url, null, { headers }),
}

/** The API. Phones and emulators reach this machine's port through `adb reverse`, so
 * 127.0.0.1 works on both; set EXPO_PUBLIC_PA_SAKHA_API when Metro starts to change it. */
export const API_URL = process.env.EXPO_PUBLIC_PA_SAKHA_API ?? 'http://127.0.0.1:8000'
