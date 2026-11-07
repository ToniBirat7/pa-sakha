const { addReleaseSigning } = require('./withReleaseSigning')

// The part of Expo's android/app/build.gradle the plugin changes, as `expo prebuild` writes it.
const TEMPLATE = `android {
    signingConfigs {
        debug {
            storeFile file('debug.keystore')
            storePassword 'android'
            keyAlias 'androiddebugkey'
            keyPassword 'android'
        }
    }
    buildTypes {
        debug {
            signingConfig signingConfigs.debug
        }
        release {
            // Caution! In production, you need to generate your own keystore file.
            signingConfig signingConfigs.debug
            minifyEnabled enableMinifyInReleaseBuilds
        }
    }
}
`

describe('withReleaseSigning', () => {
  it('signs release with the upload key and never with the debug key', () => {
    const out = addReleaseSigning(TEMPLATE)
    expect(out).toContain('storeFile file(PA_SAKHA_UPLOAD_STORE_FILE)')
    const release = out.slice(out.indexOf('buildTypes'))
    expect(release.match(/signingConfig signingConfigs\.debug/g)).toHaveLength(1) // debug's own
    expect(release).toContain('signingConfig signingConfigs.release')
    expect(out).toContain("throw new GradleException('A release build needs the upload key")
    const inserted = out.slice(out.indexOf('// pa-sakha'), out.indexOf('buildTypes'))
    expect(inserted).not.toMatch(/Password\s+['"]/) // read from properties, never written here
  })

  it('runs once however often prebuild applies it', () => {
    const once = addReleaseSigning(TEMPLATE)
    expect(addReleaseSigning(once)).toBe(once)
  })

  it('refuses a template it does not recognise rather than leave the debug key', () => {
    expect(() => addReleaseSigning('android {}')).toThrow('no signingConfigs.debug')
  })
})
