package app.pasakha.capture

import android.os.Build
import android.view.WindowInsets
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/**
 * Hands the app what arrived from outside it: text shared to Sakha from another app, or a tap
 * on the quick settings tile. Each arrival is taken once.
 */
class QuickCaptureModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("QuickCapture")

    Events("onIncoming")

    Function("takeIncoming") { Inbox.take() }

    // Asks for the keyboard through the window: a request made while the window is still
    // waiting for focus (the shade closing after a tile tap) is kept until it has focus.
    AsyncFunction("showKeyboard") {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
        appContext.currentActivity?.window?.insetsController?.show(WindowInsets.Type.ime())
      }
    }.runOnQueue(Queues.MAIN)

    // The app was already open: tell it something is waiting. Android may bring the task to
    // the front without a new intent (a launch intent matching the task's first one), so
    // coming to the foreground counts too; taking is once, so a second event finds nothing.
    OnNewIntent { if (Inbox.hasPending()) sendEvent("onIncoming") }
    OnActivityEntersForeground { if (Inbox.hasPending()) sendEvent("onIncoming") }
  }
}
