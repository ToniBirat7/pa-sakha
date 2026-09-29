package app.pasakha.capture

import android.content.Context
import android.content.Intent

/**
 * What arrived from outside the app, held in memory until the app takes it. Sakha is opened
 * with a plain launch intent, never the share itself: Android replays a task's first intent
 * when the app is reopened from Recents, and a replayed share would fill the box again.
 */
internal object Inbox {
  @Volatile private var pending: Map<String, Any>? = null

  fun take(): Map<String, Any>? = pending.also { pending = null }

  fun hasPending() = pending != null

  fun put(incoming: Map<String, Any>) {
    pending = incoming
  }

  fun launchIntent(context: Context): Intent? =
    context.packageManager.getLaunchIntentForPackage(context.packageName)?.apply {
      addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
}
