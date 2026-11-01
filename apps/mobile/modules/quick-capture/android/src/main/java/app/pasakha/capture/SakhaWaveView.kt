package app.pasakha.capture

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.view.Choreographer
import android.view.View
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.views.ExpoView
import java.lang.ref.WeakReference
import kotlin.math.PI
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/**
 * Hardware-accelerated four-harmonic listening wave (report 37 section 2, A24, A26).
 *
 * Driven by [Choreographer] on the Android UI/RenderThread pipeline with zero per-frame heap
 * allocations, direct line primitive batching via [Canvas.drawLines] (preventing Skia PathCache
 * memory inflation), and zero React re-renders. Audio input level is written via [setGlobalLevel]
 * at most 30 times per second from the JS audio recorder. When reduced motion is enabled, all
 * vertical oscillation stops and state/level is communicated through line brightness alone.
 */
class SakhaWaveView(context: Context, appContext: AppContext) :
  ExpoView(context, appContext), Choreographer.FrameCallback {

  private val density: Float = resources.displayMetrics.density
  private val lineCoords = FloatArray((POINTS - 1) * 4)
  private val xCoords = FloatArray(POINTS)

  private val paints =
    Array(HARMONICS) { k ->
      Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
        color = COLORS[k]
        strokeWidth = STROKE_DP[k] * density
      }
    }

  private var state: String = "resting"
  private var reduceMotion: Boolean = false
  private var running: Boolean = false
  private var lastFrameNs: Long = 0L
  private var phaseTimeS: Float = 0f
  private var smoothedLevel: Float = 0f
  private var beatEnergy: Float = 0f

  init {
    setWillNotDraw(false)
    activeView = WeakReference(this)
  }

  fun setState(nextState: String) {
    if (state == nextState) return
    state = nextState
    if (nextState != "listening") {
      targetLevel = 0f
    }
    invalidate()
    updateLoop()
  }

  fun setReduceMotion(enabled: Boolean) {
    if (reduceMotion == enabled) return
    reduceMotion = enabled
    invalidate()
    updateLoop()
  }

  fun onLevelChanged() {
    if (isMotionReduced()) {
      smoothedLevel = targetLevel
      invalidate()
    } else {
      updateLoop()
    }
  }

  fun onPulse() {
    beatEnergy = 1f
    if (isMotionReduced()) {
      invalidate()
    } else {
      updateLoop()
    }
  }

  private fun isMotionReduced(): Boolean =
    reduceMotion || !ValueAnimator.areAnimatorsEnabled()

  override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
    super.onSizeChanged(w, h, oldw, oldh)
    val pad = 12f * density
    val usable = max(1f, w.toFloat() - 2f * pad)
    for (i in 0 until POINTS) {
      xCoords[i] = pad + usable * (i.toFloat() / (POINTS - 1).toFloat())
    }
  }

  override fun onAttachedToWindow() {
    super.onAttachedToWindow()
    activeView = WeakReference(this)
    updateLoop()
  }

  override fun onDetachedFromWindow() {
    stopLoop()
    if (activeView?.get() === this) {
      activeView = null
    }
    super.onDetachedFromWindow()
  }

  override fun onWindowVisibilityChanged(visibility: Int) {
    super.onWindowVisibilityChanged(visibility)
    updateLoop()
  }

  private fun updateLoop() {
    val shouldRun =
      isAttachedToWindow &&
        windowVisibility == View.VISIBLE &&
        !isMotionReduced() &&
        state != "trouble"
    if (shouldRun && !running) {
      running = true
      lastFrameNs = 0L
      Choreographer.getInstance().postFrameCallback(this)
    } else if (!shouldRun && running) {
      stopLoop()
    }
  }

  private fun stopLoop() {
    if (!running) return
    running = false
    lastFrameNs = 0L
    Choreographer.getInstance().removeFrameCallback(this)
  }

  override fun doFrame(frameTimeNanos: Long) {
    if (!running) return
    val dt =
      if (lastFrameNs == 0L) (1f / 60f)
      else min(0.1f, max(0.001f, (frameTimeNanos - lastFrameNs) * 1e-9f))
    lastFrameNs = frameTimeNanos

    val speedMultiplier = if (state == "thinking") 2.0f else 1.0f
    phaseTimeS += dt * speedMultiplier

    // Fast attack (20 ms), smooth exponential release (120 ms) per report 37 section 2.1.
    val rawTarget = if (state == "listening") targetLevel else 0f
    val tau = if (rawTarget > smoothedLevel) TAU_ATTACK_S else TAU_RELEASE_S
    val alpha = 1f - exp(-dt / tau)
    smoothedLevel += (rawTarget - smoothedLevel) * alpha

    if (beatEnergy > 0.001f) {
      beatEnergy *= exp(-dt / TAU_BEAT_S)
    } else {
      beatEnergy = 0f
    }

    invalidate()
    Choreographer.getInstance().postFrameCallback(this)
  }

  override fun onDraw(canvas: Canvas) {
    super.onDraw(canvas)
    val w = width.toFloat()
    val h = height.toFloat()
    if (w <= 0f || h <= 0f) return
    val midY = h * 0.5f

    if (isMotionReduced() || state == "trouble") {
      // Reduced-motion rule: static horizontal line, communicating state/level via brightness only.
      val paint = paints[0]
      val brightness =
        when (state) {
          "trouble" -> 0.25f
          "listening" -> 0.45f + 0.55f * min(1f, max(0f, targetLevel))
          "speaking" -> 0.65f + 0.35f * beatEnergy
          "thinking" -> 0.75f
          else -> 0.40f
        }
      paint.alpha = (brightness * 255f).toInt().coerceIn(30, 255)
      canvas.drawLine(xCoords[0], midY, xCoords[POINTS - 1], midY, paint)
      return
    }

    val ampDp =
      when (state) {
        "listening" -> 6f + 46f * smoothedLevel
        "thinking" -> 13f
        "speaking" -> {
          val cadence = 0.5f + 0.5f * sin(phaseTimeS * 5.0f)
          9f + 28f * max(beatEnergy, 0.35f * cadence)
        }
        else -> {
          // Resting or choosing: slow 0.3 Hz breathing oscillation.
          val breath = 0.5f + 0.5f * sin(phaseTimeS * (2f * PI.toFloat() * 0.3f))
          4f + 4f * breath
        }
      }
    val maxAmpPx = min(h * 0.44f, ampDp * density)

    for (k in HARMONICS - 1 downTo 0) {
      val paint = paints[k]
      val boost =
        if (state == "listening") (1f + 0.35f * smoothedLevel)
        else if (state == "thinking") 1.15f
        else 1f
      paint.alpha = (BASE_ALPHA[k] * boost).toInt().coerceIn(25, 255)

      val freq = FREQ[k]
      val phase = PHASE_OFFSET[k] + VEL[k] * phaseTimeS
      val harmAmp = maxAmpPx * AMP_RATIO[k]

      var prevX = xCoords[0]
      var prevY = midY + ENVELOPE[0] * harmAmp * sin(phase)
      var lineIdx = 0
      for (i in 1 until POINTS) {
        val u = i.toFloat() / (POINTS - 1).toFloat()
        val angle = (2f * PI.toFloat() * freq * u) + phase
        val curX = xCoords[i]
        val curY = midY + ENVELOPE[i] * harmAmp * sin(angle)
        lineCoords[lineIdx++] = prevX
        lineCoords[lineIdx++] = prevY
        lineCoords[lineIdx++] = curX
        lineCoords[lineIdx++] = curY
        prevX = curX
        prevY = curY
      }
      canvas.drawLines(lineCoords, paint)
    }
  }

  companion object {
    private const val POINTS = 65
    private const val HARMONICS = 4
    private const val TAU_ATTACK_S = 0.020f
    private const val TAU_RELEASE_S = 0.120f
    private const val TAU_BEAT_S = 0.180f

    // Report 37 section 2.2 parameters for K = 4 harmonics.
    private val AMP_RATIO = floatArrayOf(1.00f, 0.70f, 0.45f, 0.25f)
    private val FREQ = floatArrayOf(1.2f, 2.4f, 3.8f, 5.6f)
    private val VEL = floatArrayOf(1.5f, -2.1f, 3.2f, -4.0f)
    private val PHASE_OFFSET = floatArrayOf(0.0f, 0.8f, 1.7f, 2.6f)
    private val STROKE_DP = floatArrayOf(2.6f, 2.0f, 1.6f, 1.2f)
    private val BASE_ALPHA = intArrayOf(225, 165, 128, 96)
    // Four harmonic wave colors aligned with Dusk tokens (Report 37, A24, palette.ts)
    private val COLORS =
      intArrayOf(
        0xFFF4B23E.toInt(), // Marigold (#F4B23E)
        0xFF8EC5EA.toInt(), // Sky (#8EC5EA)
        0xFF7FD1A4.toInt(), // Sage (#7FD1A4)
        0xFFF28C7A.toInt(), // Rose (#F28C7A)
      )

    // Precomputed spatial Gaussian window G(u) = exp(-(u - 0.5)^2 / (2 * sigma^2)), sigma = 1/3.
    private val ENVELOPE =
      FloatArray(POINTS) { i ->
        val u = i.toFloat() / (POINTS - 1).toFloat()
        val d = (u - 0.5f) / (1f / 3f)
        exp(-0.5f * d * d)
      }

    @Volatile private var targetLevel: Float = 0f
    @Volatile private var activeView: WeakReference<SakhaWaveView>? = null

    fun setGlobalLevel(level: Float) {
      targetLevel = level.coerceIn(0f, 1f)
      val view = activeView?.get() ?: return
      view.post { view.onLevelChanged() }
    }

    fun pulseGlobal() {
      val view = activeView?.get() ?: return
      view.post { view.onPulse() }
    }
  }
}
