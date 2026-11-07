package app.pasakha.capture

import android.animation.ValueAnimator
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

/**
 * Sakha's voice wave: three soft ribbons of light in the wave's marigold, rose and sky that
 * swell and fade along one line, added together where they cross so the middle runs white, in
 * the manner of a voice assistant's live wave (the founder, 2026-11-07: "smooth, intuitive and
 * beautiful", after the four-harmonic strip read as spikes).
 *
 * Each ribbon is a few bumps (Gaussian lobes) that are born, drift and die on their own clocks,
 * so the motion never repeats and never jumps: a lobe's weight follows a half sine over its
 * life. The ribbons' height eases to a target set by the state: a breath at rest, the
 * microphone's level while listening (louder is taller and quicker), a low shimmer while
 * thinking, and the syllable beats while Sakha speaks. A thin line stays at the centre so the
 * wave is visible at rest.
 *
 * Driven by [Choreographer] with no allocation per frame and no React render; the level comes
 * through [setGlobalLevel] at most 30 times a second. With reduced motion (or animations off)
 * it is a still line whose brightness carries the state. It is drawn on the dark capsule its
 * parent paints in both themes: adding light onto a light surface saturates to white (report 48
 * D1).
 */
class SakhaWaveView(context: Context, appContext: AppContext) :
  ExpoView(context, appContext), Choreographer.FrameCallback {

  private val density: Float = resources.displayMetrics.density
  private val random = Random()

  // Lobes: RIBBONS x LOBES, flat arrays so a frame allocates nothing.
  private val lobeCentre = FloatArray(RIBBONS * LOBES)
  private val lobeDrift = FloatArray(RIBBONS * LOBES)
  private val lobeWidth = FloatArray(RIBBONS * LOBES)
  private val lobeHeight = FloatArray(RIBBONS * LOBES)
  private val lobeAge = FloatArray(RIBBONS * LOBES)
  private val lobeLife = FloatArray(RIBBONS * LOBES)
  private val lobeWobble = FloatArray(RIBBONS * LOBES)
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
  private var speed: Float = 1f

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
      for (j in 0 until LOBES) {
        // Spread the first lives so the ribbons do not all bloom together.
        spawn(r * LOBES + j, random.nextFloat())
      }
    }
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

  private fun isMotionReduced(): Boolean = reduceMotion || !ValueAnimator.areAnimatorsEnabled()

  /** A new life for lobe `i`, `ageFraction` of the way through it. */
  private fun spawn(i: Int, ageFraction: Float) {
    lobeCentre[i] = -0.55f + 1.1f * random.nextFloat()
    lobeDrift[i] = (random.nextFloat() - 0.5f) * 0.16f
    lobeWidth[i] = 0.10f + 0.16f * random.nextFloat()
    lobeHeight[i] = 0.45f + 0.55f * random.nextFloat()
    lobeLife[i] = 1.6f + 2.2f * random.nextFloat()
    lobeAge[i] = ageFraction * lobeLife[i]
    lobeWobble[i] = random.nextFloat() * 2f * PI.toFloat()
  }

  override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
    super.onSizeChanged(w, h, oldw, oldh)
    val mid = h * 0.5f
    val reach = h * 0.5f
    for (r in 0 until RIBBONS) {
      val c = COLORS[r]
      val core = Color.argb(235, Color.red(c), Color.green(c), Color.blue(c))
      val edge = Color.argb(70, Color.red(c), Color.green(c), Color.blue(c))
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
        intArrayOf(Color.TRANSPARENT, Color.argb(150, 255, 255, 255), Color.TRANSPARENT),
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

    // The microphone: quick to rise (20 ms), slower to fall (140 ms), so speech reads as speech.
    val rawLevel = if (state == "listening") targetLevel else 0f
    val tau = if (rawLevel > smoothedLevel) TAU_ATTACK_S else TAU_RELEASE_S
    smoothedLevel += (rawLevel - smoothedLevel) * (1f - exp(-dt / tau))
    beatEnergy = if (beatEnergy > 0.001f) beatEnergy * exp(-dt / TAU_BEAT_S) else 0f

    // Loudness reads better on a curve: quiet speech still shows, a shout does not clip.
    val voice = smoothedLevel.coerceIn(0f, 1f).pow(0.6f)
    val targetAmp: Float
    val targetSpeed: Float
    when (state) {
      "listening" -> {
        targetAmp = 0.16f + 0.84f * voice
        targetSpeed = 0.8f + 1.6f * voice
      }
      "speaking" -> {
        val cadence = 0.5f + 0.5f * sin(clockS * 4.6f)
        targetAmp = 0.34f + 0.42f * beatEnergy + 0.14f * cadence
        targetSpeed = 1.5f
      }
      "thinking" -> {
        targetAmp = 0.24f
        targetSpeed = 0.7f
      }
      else -> {
        val breath = 0.5f + 0.5f * sin(clockS * 2f * PI.toFloat() * 0.25f)
        targetAmp = REST_AMP + 0.05f * breath
        targetSpeed = 0.45f
      }
    }
    // States hand over smoothly: no jump when Sakha starts or stops speaking.
    val ease = 1f - exp(-dt / TAU_STATE_S)
    amplitude += (targetAmp - amplitude) * ease
    speed += (targetSpeed - speed) * ease

    val step = dt * speed
    for (i in 0 until RIBBONS * LOBES) {
      lobeAge[i] += step
      lobeCentre[i] += lobeDrift[i] * step
      if (lobeAge[i] >= lobeLife[i]) spawn(i, 0f)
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
          "listening" -> 0.45f + 0.55f * min(1f, max(0f, targetLevel))
          "speaking" -> 0.65f + 0.35f * beatEnergy
          "thinking" -> 0.75f
          else -> 0.40f
        }
      val color = if (state == "trouble") COLORS[1] else COLORS[0]
      stillPaint.color = color
      stillPaint.alpha = (brightness * 255f).toInt().coerceIn(30, 255)
      stillPaint.strokeWidth = 3f * density
      canvas.drawLine(w * 0.08f, mid, w * 0.92f, mid, stillPaint)
      return
    }

    val reach = h * 0.46f * amplitude
    for (r in 0 until RIBBONS) {
      for (p in 0 until POINTS) heights[p] = 0f
      for (j in 0 until LOBES) {
        val i = r * LOBES + j
        val life = sin(PI.toFloat() * (lobeAge[i] / lobeLife[i]))
        val weight = life * life * lobeHeight[i]
        val wobble = 0.85f + 0.15f * sin(clockS * 3.1f + lobeWobble[i])
        val centre = lobeCentre[i]
        val width2 = 2f * lobeWidth[i] * lobeWidth[i]
        for (p in 0 until POINTS) {
          val x = -1f + 2f * p / (POINTS - 1).toFloat()
          val d = x - centre
          heights[p] += weight * wobble * exp(-(d * d) / width2)
        }
      }
      val path = ribbonPath
      path.rewind()
      // The top edge left to right, then the bottom edge back: one closed, mirrored ribbon.
      for (p in 0 until POINTS) {
        val x = w * p / (POINTS - 1).toFloat()
        val y = mid - reach * EDGE[p] * min(1.25f, heights[p])
        if (p == 0) path.moveTo(x, y) else path.lineTo(x, y)
      }
      for (p in POINTS - 1 downTo 0) {
        val x = w * p / (POINTS - 1).toFloat()
        path.lineTo(x, mid + reach * 0.92f * EDGE[p] * min(1.25f, heights[p]))
      }
      path.close()
      canvas.drawPath(path, ribbonPaints[r])
    }

    linePaint.strokeWidth = 1.25f * density
    canvas.drawLine(0f, mid, w, mid, linePaint)
  }

  companion object {
    private const val POINTS = 120
    private const val RIBBONS = 3
    private const val LOBES = 3
    private const val REST_AMP = 0.07f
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

    // The ribbons taper to nothing at both ends: sin(pi u)^1.5.
    private val EDGE =
      FloatArray(POINTS) { p ->
        val u = p.toFloat() / (POINTS - 1).toFloat()
        sin(PI.toFloat() * u).pow(1.5f)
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
