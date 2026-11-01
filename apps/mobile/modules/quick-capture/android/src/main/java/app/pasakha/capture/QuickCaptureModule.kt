package app.pasakha.capture

import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/**
 * Hands the app what arrived from outside it: text shared to Sakha from another app, or a tap
 * on the quick settings tile. Each arrival is taken once. Also registers [SakhaWaveView], the
 * hardware-accelerated four-harmonic listening wave (report 37 section 2, A24).
 */
class QuickCaptureModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("QuickCapture")

    Events("onIncoming")

    Function("takeIncoming") { Inbox.take() }

    Function("setWaveLevel") { level: Double ->
      SakhaWaveView.setGlobalLevel(level.toFloat())
    }

    Function("pulseWave") {
      SakhaWaveView.pulseGlobal()
    }

    Function("waveMode") {
      val isDebug =
        appContext.reactContext?.applicationInfo?.let {
          (it.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0
        } ?: false
      if (isDebug) {
        appContext.currentActivity?.intent?.getStringExtra("wave_mode") ?: "animated"
      } else {
        "animated"
      }
    }

    // The app was already open (singleTask): tell it something is waiting.
    OnNewIntent { if (Inbox.hasPending()) sendEvent("onIncoming") }

    View(SakhaWaveView::class) {
      Prop("state") { view: SakhaWaveView, state: String ->
        view.setState(state)
      }

      Prop("reduceMotion") { view: SakhaWaveView, reduce: Boolean ->
        view.setReduceMotion(reduce)
      }
    }
  }
}
