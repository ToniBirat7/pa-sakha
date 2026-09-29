package app.pasakha.capture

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

    // The app was already open (singleTask): tell it something is waiting.
    OnNewIntent { if (Inbox.hasPending()) sendEvent("onIncoming") }
  }
}
