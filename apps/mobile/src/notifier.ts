import type { Schemas } from '@pa-sakha/ts-core'
import { requireOptionalNativeModule } from 'expo'
import * as Notifications from 'expo-notifications'
import { Linking } from 'react-native'
import { type Planned, plan, type Trigger } from './notifications'
import type { ItemAction } from './session'

// The device side of src/notifications.ts: one channel, the permission prompt, and the
// Done and Later buttons on a reminder.

const CHANNEL = 'sakha'
const REMINDER = 'reminder'

export type Notifier = {
  /** Replaces every scheduled notification with the plan for these settings and items. */
  sync: (settings: Schemas['SettingsIn'] | null, items: Schemas['ItemOut'][]) => Promise<void>
  /** Cancels everything, so a signed-out phone never shows someone's reminders. */
  clear: () => Promise<void>
  /** What keeps reminders on time here (report 41); absent where there is nothing to ask. */
  onTime?: () => OnTime
  /** Android's page where the person allows alarms and reminders for Sakha. */
  askExact?: () => void
  /** Sakha's app settings, where the phone's battery limits on it are. */
  openSettings?: () => Promise<void>
}

/** Whether a reminder rings on the minute (an exact alarm), and whether the phone may stop
 * Sakha in the background, when it then rings late or not at all. */
export type OnTime = { exact: boolean; background: boolean }

type OnTimeModule = {
  exactAlarms(): boolean
  backgroundAllowed(): boolean
  askExactAlarms(): void
}

// From modules/quick-capture; absent in tests and on platforms without it.
const native = requireOptionalNativeModule<OnTimeModule>('QuickCapture')

function trigger(t: Trigger): Notifications.NotificationTriggerInput {
  const T = Notifications.SchedulableTriggerInputTypes
  switch (t.type) {
    case 'daily':
      return { type: T.DAILY, hour: t.hour, minute: t.minute, channelId: CHANNEL }
    case 'weekly':
      return {
        type: T.WEEKLY,
        weekday: t.weekday,
        hour: t.hour,
        minute: t.minute,
        channelId: CHANNEL,
      }
    case 'date':
      return { type: T.DATE, date: t.date, channelId: CHANNEL }
  }
}

let ready: Promise<boolean> | null = null

/** Once per launch: the channel (Android asks for permission only after one exists), the
 * reminder buttons, and the permission. Whether a reminder's text shows on the lock screen is
 * the person's own Android setting: apps cannot set a channel's lock-screen visibility, and each
 * notification keeps Android's default, private. */
function prepare(): Promise<boolean> {
  ready ??= (async () => {
    Notifications.setNotificationHandler({
      handleNotification: async () => ({
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: false,
        shouldSetBadge: false,
      }),
    })
    await Notifications.setNotificationChannelAsync(CHANNEL, {
      name: 'Rituals and reminders',
      importance: Notifications.AndroidImportance.DEFAULT,
    })
    await Notifications.setNotificationCategoryAsync(REMINDER, [
      { identifier: 'done', buttonTitle: 'Done' },
      { identifier: 'later', buttonTitle: 'Later' },
    ])
    const current = await Notifications.getPermissionsAsync()
    if (current.granted) return true
    return (await Notifications.requestPermissionsAsync()).granted
  })()
  return ready
}

async function schedule(planned: Planned[]): Promise<void> {
  await Notifications.cancelAllScheduledNotificationsAsync()
  for (const p of planned) {
    await Notifications.scheduleNotificationAsync({
      identifier: p.id,
      content: {
        title: p.title,
        body: p.body,
        data: p.data,
        ...(p.data.kind === 'reminder' ? { categoryIdentifier: REMINDER } : {}),
      },
      trigger: trigger(p.trigger),
    })
  }
}

export const deviceNotifier: Notifier = {
  sync: async (settings, items) => {
    // No settings yet (before onboarding): no rituals, but the person's reminders still ring.
    const rules = settings ?? { timezone: 'UTC', rituals_on: false }
    if (await prepare()) await schedule(plan(rules, items))
  },
  clear: () => Notifications.cancelAllScheduledNotificationsAsync(),
  ...(native && {
    onTime: () => ({ exact: native.exactAlarms(), background: native.backgroundAllowed() }),
    askExact: () => native.askExactAlarms(),
    openSettings: () => Linking.openSettings(),
  }),
}

/** Done or Later pressed on a reminder: act on the item, then clear the notification. */
export function listenForActions(act: (itemId: string, action: ItemAction) => Promise<void>) {
  const subscription = Notifications.addNotificationResponseReceivedListener((response) => {
    const data = response.notification.request.content.data as Planned['data'] | undefined
    const action = { done: 'done', later: 'snooze' }[response.actionIdentifier] as
      | ItemAction
      | undefined
    if (!action || !data?.itemId) return
    void act(data.itemId, action)
      .then(() => Notifications.dismissNotificationAsync(response.notification.request.identifier))
      .catch(() => {
        // Offline or signed out: the reminder stays, and the item waits in Today.
      })
  })
  return () => subscription.remove()
}
