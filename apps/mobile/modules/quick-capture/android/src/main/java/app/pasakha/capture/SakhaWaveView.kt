package app.pasakha.capture

import android.content.Context
import android.graphics.BlendMode
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.Shader
import android.os.Build
import android.provider.Settings
import android.view.Choreographer
import android.view.View
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.views.ExpoView
import java.lang.ref.WeakReference
import java.util.Random
import kotlin.math.PI
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Sakha's voice wave, in the manner of a phone assistant's: three ribbons of light in the
 * wave's marigold, rose and sky, each the sum of a few travelling sine waves held in Gaussian
 * windows, mirrored above and below one luminous line and added together where they cross
 * (the founder, 2026-11-07: the iOS 11 Siri wave, "two states, idle and active").
 *
 * Idle, the ribbons rest in a breathing line; active, their height follows the sound: the
 * microphone's level while listening, Sakha's own voice while it speaks (`level` events timed
 * to the player), with the brain's beats as a fallback. Thinking is a low shimmer travelling
 * along the line. Each wave's weight rises and falls over a life of its own, so the motion
 * never repeats and never jumps, and the height eases between states.
 *
 * Driven by [Choreographer] with no allocation per frame and no React render. With reduced
 * motion (or animations off) it is a still line whose brightness carries the state. It is
 * drawn on the dark dock its parent paints in both themes: adding light onto a light surface
 * saturates to white (report 48 D1).
 */
class SakhaWaveView(context: Context, appContext: AppContext) :
  ExpoView(context, appContext), Choreographer.FrameCallback {

  private val density: Float = resources.displayMetrics.density
  private val random = Random()

  // Waves: RIBBONS x WAVES, flat arrays so a frame allocates nothing.
  private val freq = FloatArray(RIBBONS * WAVES) // cycles across the width
  private val speed = FloatArray(RIBBONS * WAVES) // radians a second, signed
  private val phase = FloatArray(RIBBONS * WAVES)
  private val centre = FloatArray(RIBBONS * WAVES)
  private val drift = FloatArray(RIBBONS * WAVES)
  private val sigma = FloatArray(RIBBONS * WAVES)
  private val weight = FloatArray(RIBBONS * WAVES)
  private val age = FloatArray(RIBBONS * WAVES)
  private val life = FloatArray(RIBBONS * WAVES)
  private val heights = FloatArray(POINTS)

  private val ribbonPath = Path()
  private val ribbonPaints = Array(RIBBONS) { Paint(Paint.ANTI_ALIAS_FLAG) }
  private val linePaint =
    Paint(Paint.ANTI_ALIAS_FLAG).apply {
      style = Paint.Style.STROKE
      strokeCap = Paint.Cap.ROUND
    }
  private val stillPaint =
    Paint(Paint.ANTI_ALIAS_FLAG).apply {
      style = Paint.Style.STROKE
      strokeCap = Paint.Cap.ROUND
    }

  private var state: String = "resting"
  private var reduceMotion: Boolean = false
  private var running: Boolean = false
  private var lastFrameNs: Long = 0L
  private var clockS: Float = 0f
  private var smoothedLevel: Float = 0f
  private var beatEnergy: Float = 0f
  private var amplitude: Float = REST_AMP
  private var tempo: Float = 1f

  init {
    setWillNotDraw(false)
    activeView = WeakReference(this)
    for (r in 0 until RIBBONS) {
      ribbonPaints[r].style = Paint.Style.FILL
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        ribbonPaints[r].blendMode = BlendMode.PLUS
      } else {
        ribbonPaints[r].xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
      }
      for (m in 0 until WAVES) spawn(r * WAVES + m, random.nextFloat())
    }
  }

  fun setState(nextState: String) {
    if (state == nextState) return
    state = nextState
    if (nextState != "listening" && nextState != "speaking") {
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

  /**
   * The person asked for less motion, or set the animator scale to zero in developer options.
   * Battery Saver is not reduced motion: `ValueAnimator.areAnimatorsEnabled()` is false under
   * it too, and the wave is the one animation on the screen, so it would have shown a still
   * line with every setting on (report 55 section 1).
   */
  private fun isMotionReduced(): Boolean = reduceMotion || animatorScaleIsZero()

  private fun animatorScaleIsZero(): Boolean =
    try {
      Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    } catch (e: Exception) {
      false
    }

  /** A new life for wave `i`, `ageFraction` of the way through it. */
  private fun spawn(i: Int, ageFraction: Float) {
    freq[i] = 1.1f + 1.3f * random.nextFloat()
    speed[i] = (1.8f + 2.4f * random.nextFloat()) * (if (random.nextBoolean()) 1f else -1f)
    phase[i] = random.nextFloat() * 2f * PI.toFloat()
    centre[i] = -0.5f + 1.0f * random.nextFloat()
    drift[i] = (random.nextFloat() - 0.5f) * 0.12f
    sigma[i] = 0.22f + 0.22f * random.nextFloat()
    weight[i] = 0.55f + 0.45f * random.nextFloat()
    life[i] = 2.2f + 2.6f * random.nextFloat()
    age[i] = ageFraction * life[i]
  }

  override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
    super.onSizeChanged(w, h, oldw, oldh)
    val mid = h * 0.5f
    val reach = h * 0.5f
    for (r in 0 until RIBBONS) {
      val c = COLORS[r]
      val core = Color.argb(225, Color.red(c), Color.green(c), Color.blue(c))
      val edge = Color.argb(60, Color.red(c), Color.green(c), Color.blue(c))
      ribbonPaints[r].shader =
        LinearGradient(
          0f,
          mid - reach,
          0f,
          mid + reach,
          intArrayOf(edge, core, edge),
          floatArrayOf(0f, 0.5f, 1f),
          Shader.TileMode.CLAMP,
        )
    }
    linePaint.shader =
      LinearGradient(
        0f,
        0f,
        w.toFloat(),
        0f,
        intArrayOf(Color.TRANSPARENT, Color.argb(190, 255, 255, 255), Color.TRANSPARENT),
        floatArrayOf(0f, 0.5f, 1f),
        Shader.TileMode.CLAMP,
      )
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
    clockS += dt

    // The sound: quick to rise (20 ms), slower to fall (140 ms), so speech reads as speech.
    val heard = state == "listening" || state == "speaking"
    val rawLevel = if (heard) targetLevel else 0f
    val tau = if (rawLevel > smoothedLevel) TAU_ATTACK_S else TAU_RELEASE_S
    smoothedLevel += (rawLevel - smoothedLevel) * (1f - exp(-dt / tau))
    beatEnergy = if (beatEnergy > 0.001f) beatEnergy * exp(-dt / TAU_BEAT_S) else 0f

    // Loudness reads better on a curve: quiet speech still shows, a shout does not clip.
    val voice = smoothedLevel.coerceIn(0f, 1f).pow(0.6f)
    val targetAmp: Float
    val targetTempo: Float
    when (state) {
      "listening" -> {
        targetAmp = ACTIVE_AMP + (1f - ACTIVE_AMP) * voice
        targetTempo = 0.9f + 1.4f * voice
      }
      "speaking" -> {
        val sound = max(voice, 0.55f * beatEnergy)
        targetAmp = ACTIVE_AMP + (1f - ACTIVE_AMP) * sound
        targetTempo = 1.1f + 1.2f * sound
      }
      "thinking" -> {
        targetAmp = 0.22f
        targetTempo = 1.5f
      }
      else -> {
        val breath = 0.5f + 0.5f * sin(clockS * 2f * PI.toFloat() * 0.25f)
        targetAmp = REST_AMP + 0.06f * breath
        targetTempo = 0.5f
      }
    }
    // States hand over smoothly: no jump when Sakha starts or stops speaking.
    val ease = 1f - exp(-dt / TAU_STATE_S)
    amplitude += (targetAmp - amplitude) * ease
    tempo += (targetTempo - tempo) * ease

    val step = dt * tempo
    for (i in 0 until RIBBONS * WAVES) {
      age[i] += step
      phase[i] += speed[i] * step
      centre[i] += drift[i] * step
      if (age[i] >= life[i]) spawn(i, 0f)
    }

    invalidate()
    Choreographer.getInstance().postFrameCallback(this)
  }

  override fun onDraw(canvas: Canvas) {
    super.onDraw(canvas)
    val w = width.toFloat()
    val h = height.toFloat()
    if (w <= 0f || h <= 0f) return
    val mid = h * 0.5f

    if (isMotionReduced() || state == "trouble") {
      val brightness =
        when (state) {
          "trouble" -> 0.30f
          "listening", "speaking" -> 0.45f + 0.55f * min(1f, max(0f, targetLevel))
          "thinking" -> 0.75f
          else -> 0.40f
        }
      stillPaint.color = if (state == "trouble") COLORS[1] else COLORS[0]
      stillPaint.alpha = (brightness * 255f).toInt().coerceIn(30, 255)
      stillPaint.strokeWidth = 3f * density
      canvas.drawLine(w * 0.08f, mid, w * 0.92f, mid, stillPaint)
      return
    }

    val reach = h * 0.48f * amplitude
    // Thinking: a shimmer travels along the line.
    val shimmerAt = sin(clockS * 1.6f) * 0.7f
    val thinking = state == "thinking"
    for (r in 0 until RIBBONS) {
      for (p in 0 until POINTS) heights[p] = 0f
      for (m in 0 until WAVES) {
        val i = r * WAVES + m
        val lifeWeight = sin(PI.toFloat() * (age[i] / life[i]))
        val wgt = lifeWeight * lifeWeight * weight[i]
        val c = centre[i]
        val twoSigma2 = 2f * sigma[i] * sigma[i]
        val k = 2f * PI.toFloat() * freq[i]
        val ph = phase[i]
        for (p in 0 until POINTS) {
          val x = XS[p]
          val d = x - c
          heights[p] += wgt * sin(k * x + ph) * exp(-(d * d) / twoSigma2)
        }
      }
      val path = ribbonPath
      path.rewind()
      // A soft absolute value: the humps meet in a curve, not a point.
      for (p in 0 until POINTS) {
        val y = heights[p]
        var lift = sqrt(y * y + SOFT) * EDGE[p]
        if (thinking) {
          val d = XS[p] - shimmerAt
          lift *= 0.45f + 0.75f * exp(-(d * d) / 0.08f)
        }
        heights[p] = min(1.3f, lift)
      }
      for (p in 0 until POINTS) {
        val x = w * p / (POINTS - 1).toFloat()
        val y = mid - reach * heights[p]
        if (p == 0) path.moveTo(x, y) else path.lineTo(x, y)
      }
      for (p in POINTS - 1 downTo 0) {
        path.lineTo(w * p / (POINTS - 1).toFloat(), mid + reach * 0.85f * heights[p])
      }
      path.close()
      canvas.drawPath(path, ribbonPaints[r])
    }

    linePaint.strokeWidth = 1.5f * density
    canvas.drawLine(0f, mid, w, mid, linePaint)
  }

  companion object {
    private const val POINTS = 110
    private const val RIBBONS = 3
    private const val WAVES = 3
    private const val REST_AMP = 0.12f // of the half height: a line that breathes
    private const val ACTIVE_AMP = 0.26f // the floor while sound is expected
    private const val SOFT = 0.004f
    private const val TAU_ATTACK_S = 0.020f
    private const val TAU_RELEASE_S = 0.140f
    private const val TAU_BEAT_S = 0.200f
    private const val TAU_STATE_S = 0.180f

    // The design system's wave colours (packages/ui tokens `wave`).
    private val COLORS =
      intArrayOf(
        0xFFF4B23E.toInt(), // marigold
        0xFFF28C7A.toInt(), // rose
        0xFF8EC5EA.toInt(), // sky
      )

    // x from -1 to 1 across the width, and the ribbons' taper to nothing at both ends.
    private val XS = FloatArray(POINTS) { p -> -1f + 2f * p / (POINTS - 1).toFloat() }
    private val EDGE =
      FloatArray(POINTS) { p ->
        val x = XS[p]
        (1f - x * x).pow(1.5f)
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
