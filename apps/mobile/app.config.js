// Only the bundle an APK embeds (Gradle's `export:embed --dev false`) is checked:
// `expo export` also runs as production, for the gate's offline bundle size.
module.exports = ({ config }) => {
  const devFlag = process.argv.indexOf('--dev')
  const releaseBundle =
    process.argv.includes('export:embed') && devFlag !== -1 && process.argv[devFlag + 1] === 'false'
  if (releaseBundle) {
    const apiUrl = process.env.EXPO_PUBLIC_PA_SAKHA_API
    let valid = false
    if (apiUrl?.startsWith('https://')) {
      try {
        valid = Boolean(new URL(apiUrl).hostname)
      } catch {
        // An HTTPS prefix alone is not a usable API address.
      }
    }
    if (!valid) {
      throw new Error('Release builds require EXPO_PUBLIC_PA_SAKHA_API to be a valid https:// URL')
    }
  }
  return config
}
