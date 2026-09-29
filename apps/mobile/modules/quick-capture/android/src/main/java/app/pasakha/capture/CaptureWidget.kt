package app.pasakha.capture

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.widget.RemoteViews

/** The home-screen widget: a capture bar that opens Sakha with the keyboard in the box. */
class CaptureWidget : AppWidgetProvider() {
  override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
    val open = PendingIntent.getActivity(
      context,
      0,
      CaptureActivity.intent(context),
      PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
    val views = RemoteViews(context.packageName, R.layout.sakha_capture_widget).apply {
      setOnClickPendingIntent(R.id.sakha_capture_widget, open)
    }
    manager.updateAppWidget(ids, views)
  }
}
