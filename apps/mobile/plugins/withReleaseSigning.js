const { withAppBuildGradle } = require('expo/config-plugins')

/**
 * Release builds signed with Sakha's own upload key (ADR 0039: the APK is sent to testers by
 * hand). Expo's template signs release with the debug keystore, whose password is public, so
 * anyone could sign an APK that installs over Sakha and takes its sign-in. The key and its
 * passwords never enter the repository: Gradle reads them as project properties, from
 * `ORG_GRADLE_PROJECT_PA_SAKHA_UPLOAD_*` in the environment (apps/mobile/README.md), and a
 * release build without them fails instead of falling back to the debug key.
 */
const MARK = '// pa-sakha: release signing'

const RELEASE_CONFIG = `
        release {
            ${MARK}
            if (project.hasProperty('PA_SAKHA_UPLOAD_STORE_FILE')) {
                storeFile file(PA_SAKHA_UPLOAD_STORE_FILE)
                storePassword PA_SAKHA_UPLOAD_STORE_PASSWORD
                keyAlias PA_SAKHA_UPLOAD_KEY_ALIAS
                keyPassword PA_SAKHA_UPLOAD_KEY_PASSWORD
            }
        }`

const REFUSE = `
${MARK}
gradle.taskGraph.whenReady { graph ->
    def release = graph.allTasks.any { it.project == project && it.name.toLowerCase().contains('release') }
    if (release && !project.hasProperty('PA_SAKHA_UPLOAD_STORE_FILE')) {
        throw new GradleException('A release build needs the upload key: see apps/mobile/README.md')
    }
}
`

function addReleaseSigning(gradle) {
  if (gradle.includes(MARK)) return gradle
  const debugConfig = /(signingConfigs\s*\{\s*debug\s*\{[^}]*\})/
  if (!debugConfig.test(gradle)) throw new Error('withReleaseSigning: no signingConfigs.debug')
  let out = gradle.replace(debugConfig, `$1${RELEASE_CONFIG}`)
  const releaseType =
    /(buildTypes\s*\{[\s\S]*?release\s*\{[\s\S]*?)signingConfig signingConfigs\.debug/
  if (!releaseType.test(out)) throw new Error('withReleaseSigning: no release build type')
  out = out.replace(releaseType, '$1signingConfig signingConfigs.release')
  return out + REFUSE
}

module.exports = function withReleaseSigning(config) {
  return withAppBuildGradle(config, (mod) => {
    mod.modResults.contents = addReleaseSigning(mod.modResults.contents)
    return mod
  })
}
module.exports.addReleaseSigning = addReleaseSigning
