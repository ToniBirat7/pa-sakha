package app.pasakha.capture

import android.app.AlarmManager
import android.content.Intent
import android.media.MediaRecorder
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import kotlin.math.log10
import kotlin.math.max

/**
 * Hands the app what arrived from outside it: text shared to Sakha from another app, or a tap
 * on the quick settings tile. Each arrival is taken once. Also registers [SakhaWaveView], the
 * hardware-accelerated four-harmonic listening wave (report 37 section 2, A24), and native
 * streamable Ogg Opus recording via Android MediaRecorder (A28), and what keeps reminders on
 * time (report 41 steps 1 and 2).
 */
class QuickCaptureModule : Module() {
  private companion object {
    const val CLIP_KEPT_MS = 10 * 60 * 1000L
  }

  private var mediaRecorder: MediaRecorder? = null
  private var outputFile: File? = null
  private var isRecording = false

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

    Function("startRecording") {
      val context = appContext.reactContext ?: throw IllegalStateException("React context is null")
      stopInternal()

      val dir = File(context.cacheDir, "audio").apply { mkdirs() }
      // Clips are the person's voice: none outlives its upload by long (a clip still being
      // sent is minutes younger than this).
      val stale = System.currentTimeMillis() - CLIP_KEPT_MS
      dir.listFiles()?.forEach { if (it.name.startsWith("voice_") && it.lastModified() < stale) it.delete() }
      val file = File(dir, "voice_${System.currentTimeMillis()}.ogg")
      outputFile = file

      val recorder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        MediaRecorder(context)
      } else {
        @Suppress("DEPRECATION")
        MediaRecorder()
      }

      recorder.apply {
        setAudioSource(MediaRecorder.AudioSource.MIC)
        setOutputFormat(MediaRecorder.OutputFormat.OGG)
        setAudioEncoder(MediaRecorder.AudioEncoder.OPUS)
        setAudioSamplingRate(16000)
        setAudioEncodingBitRate(32000)
        setOutputFile(file.absolutePath)
        prepare()
        start()
      }

      mediaRecorder = recorder
      isRecording = true
      uriOf(file)
    }

    Function("getRecordingStatus") {
      val rec = mediaRecorder
      val active = isRecording && rec != null
      val maxAmp = if (active) {
        try {
          rec?.maxAmplitude ?: 0
        } catch (_: Exception) {
          0
        }
      } else {
        0
      }

      val db = if (maxAmp > 0) {
        val ratio = maxAmp.toDouble() / 32767.0
        max(-100.0, 20.0 * log10(ratio))
      } else {
        -100.0
      }

      mapOf(
        "isRecording" to active,
        "metering" to db,
        "uri" to outputFile?.let(::uriOf)
      )
    }

    Function("stopRecording") {
      val path = outputFile?.let(::uriOf)
      stopInternal()
      path
    }

    // Whether a reminder rings on the minute: Expo sets an exact alarm only when this is true,
    // which Android 14 and later leave to the person (granted on install before that).
    Function("exactAlarms") {
      val context = appContext.reactContext ?: throw IllegalStateException("React context is null")
      Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
        context.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()
    }

    // Whether the phone leaves Sakha alone in the background (no battery limit on it).
    Function("backgroundAllowed") {
      val context = appContext.reactContext ?: throw IllegalStateException("React context is null")
      context.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(context.packageName)
    }

    // Android's own page where the person allows alarms and reminders for Sakha.
    Function("askExactAlarms") {
      val activity = appContext.currentActivity ?: throw IllegalStateException("No activity")
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        activity.startActivity(
          Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:${activity.packageName}"))
        )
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

  // A file:// URI, not a bare path: React Native's upload opens a FormData part through the
  // content resolver, which finds no provider for a path with no scheme and sends nothing.
  private fun uriOf(file: File): String = Uri.fromFile(file).toString()

  private fun stopInternal() {
    isRecording = false
    try {
      mediaRecorder?.apply {
        stop()
        release()
      }
    } catch (_: Exception) {
      try {
        mediaRecorder?.release()
      } catch (_: Exception) {}
    } finally {
      mediaRecorder = null
    }
  }
}
