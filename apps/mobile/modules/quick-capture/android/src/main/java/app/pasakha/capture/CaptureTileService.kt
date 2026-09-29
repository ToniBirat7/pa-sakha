package app.pasakha.capture

import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

/** The quick settings tile: one tap opens Sakha with the keyboard in the capture box. */
class CaptureTileService : TileService() {
  override fun onStartListening() {
    qsTile?.run {
      state = Tile.STATE_INACTIVE
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) subtitle = "Capture"
      updateTile()
    }
  }

  override fun onClick() {
    val intent = Inbox.launchIntent(this) ?: return
    // Capture needs the phone unlocked: what is in Today is private.
    val capture = {
      Inbox.put(mapOf("capture" to true))
      open(intent)
    }
    if (isLocked) unlockAndRun { capture() } else capture()
  }

  private fun open(intent: Intent) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
      val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
      startActivityAndCollapse(PendingIntent.getActivity(this, 0, intent, flags))
    } else {
      @Suppress("DEPRECATION")
      startActivityAndCollapse(intent)
    }
  }
}
