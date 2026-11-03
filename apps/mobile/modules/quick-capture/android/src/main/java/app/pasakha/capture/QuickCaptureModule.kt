package app.pasakha.capture

import android.media.MediaRecorder
import android.os.Build
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import kotlin.math.log10
import kotlin.math.max

/**
 * Hands the app what arrived from outside it: text shared to Sakha from another app, or a tap
 * on the quick settings tile. Each arrival is taken once. Also registers [SakhaWaveView], the
 * hardware-accelerated four-harmonic listening wave (report 37 section 2, A24), and native
 * streamable Ogg Opus recording via Android MediaRecorder (A28).
 */
class QuickCaptureModule : Module() {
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
      file.absolutePath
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
        "uri" to outputFile?.absolutePath
      )
    }

    Function("stopRecording") {
      val path = outputFile?.absolutePath
      stopInternal()
      path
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
