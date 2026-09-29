package app.pasakha.capture

import android.app.Activity
import android.content.Intent
import android.os.Bundle

/** The share target: takes the shared text, opens Sakha, and is gone before it is drawn. */
class ShareActivity : Activity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
    if (intent.action == Intent.ACTION_SEND && !text.isNullOrEmpty()) {
      Inbox.put(mapOf("text" to text))
      Inbox.launchIntent(this)?.let(::startActivity)
    }
    finish()
  }
}
