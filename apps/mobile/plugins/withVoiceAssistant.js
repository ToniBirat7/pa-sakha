const { withAndroidManifest } = require('expo/config-plugins')

/**
 * Config plugin for Sakha as an Android voice assistant (ADR 0035, V3):
 * attaches `@xml/shortcuts` ("Talk to Sakha") to `MainActivity` so a long press on the
 * launcher icon opens the listening sheet directly. The `AssistActivity` and
 * `SakhaVoiceInteractionService` declarations live in `modules/quick-capture/android`.
 */
module.exports = function withVoiceAssistant(config) {
  return withAndroidManifest(config, (mod) => {
    const app = mod.modResults.manifest.application?.[0]
    if (!app?.activity) return mod
    const main = app.activity.find((a) => a.$?.['android:name'] === '.MainActivity')
    if (!main) return mod
    main['meta-data'] = main['meta-data'] ?? []
    const hasShortcuts = main['meta-data'].some(
      (m) => m.$?.['android:name'] === 'android.app.shortcuts',
    )
    if (!hasShortcuts) {
      main['meta-data'].push({
        $: {
          'android:name': 'android.app.shortcuts',
          'android:resource': '@xml/shortcuts',
        },
      })
    }
    return mod
  })
}
