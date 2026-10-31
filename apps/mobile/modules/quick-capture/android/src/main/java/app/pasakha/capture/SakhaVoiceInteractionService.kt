package app.pasakha.capture

import android.content.Context
import android.os.Bundle
import android.service.voice.VoiceInteractionService
import android.service.voice.VoiceInteractionSession
import android.service.voice.VoiceInteractionSessionService

/**
 * Android default digital assistant role (`ROLE_ASSISTANT`, ADR 0035): when the user holds the
 * power button or swipes from the assistant corner, `SakhaVoiceSession` puts `{ listen: true }`
 * into `Inbox` and brings `MainActivity` to the front with the listening sheet open.
 */
class SakhaVoiceInteractionService : VoiceInteractionService()

class SakhaVoiceSessionService : VoiceInteractionSessionService() {
  override fun onNewSession(args: Bundle?): VoiceInteractionSession = SakhaVoiceSession(this)
}

internal class SakhaVoiceSession(context: Context) : VoiceInteractionSession(context) {
  override fun onShow(args: Bundle?, showFlags: Int) {
    super.onShow(args, showFlags)
    Inbox.put(mapOf("listen" to true))
    Inbox.launchIntent(context)?.let { context.startActivity(it) }
    hide()
  }
}
