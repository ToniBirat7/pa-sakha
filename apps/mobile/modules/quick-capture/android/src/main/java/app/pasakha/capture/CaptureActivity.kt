package app.pasakha.capture

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle

/**
 * The way in from outside the app: text shared to Sakha, or a tap on the home-screen widget.
 * It notes what arrived, opens Sakha, and is gone before it is drawn.
 */
class CaptureActivity : Activity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
    val incoming = when {
      intent.action == Intent.ACTION_SEND && !text.isNullOrEmpty() -> mapOf("text" to text)
      intent.action == ACTION_CAPTURE -> mapOf("capture" to true)
      else -> null
    }
    if (incoming != null) {
      Inbox.put(incoming)
      Inbox.launchIntent(this)?.let(::startActivity)
    }
    finish()
  }

  companion object {
    const val ACTION_CAPTURE = "app.pasakha.capture.CAPTURE"

    /** Opens the capture box (the widget). */
    fun intent(context: Context): Intent =
      Intent(context, CaptureActivity::class.java)
        .setAction(ACTION_CAPTURE)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
  }
}
