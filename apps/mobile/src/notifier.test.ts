import * as Notifications from 'expo-notifications'
import { deviceNotifier, listenForActions } from './notifier'

jest.mock('expo-notifications', () => ({
  SchedulableTriggerInputTypes: { DAILY: 'daily', WEEKLY: 'weekly', DATE: 'date' },
  AndroidImportance: { DEFAULT: 3 },
  setNotificationHandler: jest.fn(),
  setNotificationChannelAsync: jest.fn(async () => null),
  setNotificationCategoryAsync: jest.fn(async () => null),
  getPermissionsAsync: jest.fn(async () => ({ granted: true })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true })),
  cancelAllScheduledNotificationsAsync: jest.fn(async () => undefined),
  scheduleNotificationAsync: jest.fn(async () => 'id'),
  dismissNotificationAsync: jest.fn(async () => undefined),
  addNotificationResponseReceivedListener: jest.fn(),
}))

const mocked = jest.mocked(Notifications)

describe('the device notifier', () => {
  it('creates the channel and schedules the plan fresh', async () => {
    await deviceNotifier.sync({ timezone: 'Asia/Kathmandu', rituals_on: false }, [
      {
        id: 'i1',
        title: 'Pay rent',
        kind: 'task',
        status: 'open',
        person: null,
        due_at: null,
        all_day: false,
        remind_at: new Date(Date.now() + 3_600_000).toISOString(),
        direction: null,
      },
    ])
    expect(mocked.setNotificationChannelAsync).toHaveBeenCalledWith(
      'sakha',
      expect.objectContaining({ name: 'Rituals and reminders' }),
    )
    expect(mocked.cancelAllScheduledNotificationsAsync).toHaveBeenCalled()
    expect(mocked.scheduleNotificationAsync).toHaveBeenCalledWith({
      identifier: 'reminder-i1',
      content: expect.objectContaining({ body: 'Pay rent', categoryIdentifier: 'reminder' }),
      trigger: expect.objectContaining({ type: 'date', channelId: 'sakha' }),
    })
  })

  it('turns Later into a snooze and ignores a plain tap', async () => {
    const act = jest.fn(async () => undefined)
    mocked.addNotificationResponseReceivedListener.mockReturnValue({ remove: jest.fn() })
    listenForActions(act)
    const listener = mocked.addNotificationResponseReceivedListener.mock.calls[0]?.[0]
    const response = (actionIdentifier: string) =>
      ({
        actionIdentifier,
        notification: {
          request: { identifier: 'reminder-i1', content: { data: { itemId: 'i1' } } },
        },
      }) as unknown as Notifications.NotificationResponse
    listener?.(response('later'))
    listener?.(response('expo.modules.notifications.actions.DEFAULT'))
    await Promise.resolve()
    expect(act).toHaveBeenCalledTimes(1)
    expect(act).toHaveBeenCalledWith('i1', 'snooze')
  })
})

it('still schedules reminders before onboarding has saved any settings', async () => {
  mocked.scheduleNotificationAsync.mockClear()
  await deviceNotifier.sync(null, [
    {
      id: 'i2',
      title: 'Call Sita',
      kind: 'task',
      status: 'open',
      person: null,
      due_at: null,
      all_day: false,
      remind_at: new Date(Date.now() + 3_600_000).toISOString(),
      direction: null,
    },
  ])
  const ids = mocked.scheduleNotificationAsync.mock.calls.map((c) => c[0].identifier)
  expect(ids).toEqual(['reminder-i2'])
})
