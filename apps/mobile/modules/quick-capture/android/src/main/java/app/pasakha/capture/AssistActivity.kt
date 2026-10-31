package app.pasakha.capture

import android.app.Activity
import android.os.Bundle

/**
 * Launched by the home-screen app shortcut ("Talk to Sakha") or the Android digital assistant
 * gesture (`ACTION_ASSIST` / `ACTION_VOICE_COMMAND` / `VoiceInteractionSession`, ADR 0035):
 * records that the listening sheet should open, starts MainActivity with a clean launch intent,
 * and finishes immediately.
 */
class AssistActivity : Activity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    Inbox.put(mapOf("listen" to true))
    Inbox.launchIntent(this)?.let(::startActivity)
    finish()
  }
}
