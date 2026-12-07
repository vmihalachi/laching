package laching.core.scheduling

import laching.core.random.SplitMix64
import laching.testing.MockBusy
import laching.testing.MockClock
import laching.testing.MockIdle
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId
import kotlin.test.Test
import kotlin.test.assertEquals

/** [ReminderScheduler.upcomingReminders], as `ReminderSchedulerTests.swift` checks it: the dates an app schedules ahead. */
class UpcomingRemindersTests {
    private val zone = ZoneId.of("UTC")

    /** Monday 2026-09-28, a working day on the default schedule (9–18, Monday to Friday, 45 min). */
    private fun monday(
        hour: Int,
        minute: Int = 0,
    ): Instant = LocalDateTime.of(2026, 9, 28, hour, minute).atZone(zone).toInstant()

    private fun tuesday(
        hour: Int,
        minute: Int = 0,
    ): Instant = monday(hour, minute).plusSeconds(86_400)

    private fun makeScheduler(start: Instant): ReminderScheduler =
        ReminderScheduler(SchedulerConfig(), MockClock(start), MockIdle(), MockBusy(), timeZone = zone)

    @Test
    fun `upcoming reminders follow the interval`() {
        val s = makeScheduler(monday(9, 30))
        assertEquals(listOf(monday(10, 15), monday(11), monday(11, 45)), s.upcomingReminders(monday(9, 30), monday(12)))
        assertEquals(listOf(monday(10, 15), monday(11)), s.upcomingReminders(monday(9, 30), monday(12), limit = 2))
        assertEquals(monday(10, 15), s.nextFireDate, "planning leaves the scheduler as it was")
    }

    @Test
    fun `upcoming reminders skip to the next active day`() {
        val s = makeScheduler(monday(17))
        assertEquals(
            listOf(monday(17, 45), tuesday(9, 45), tuesday(10, 30)),
            s.upcomingReminders(monday(17), tuesday(11)),
        )
    }

    @Test
    fun `upcoming reminders start after a pause`() {
        val s = makeScheduler(monday(10))
        s.pauseUntil(monday(11))
        assertEquals(listOf(monday(11, 45), monday(12, 30)), s.upcomingReminders(monday(10), monday(13)))
    }

    @Test
    fun `upcoming reminders follow a restored date`() {
        val s = makeScheduler(monday(10))
        s.restore(monday(10, 5))
        assertEquals(listOf(monday(10, 5), monday(10, 50)), s.upcomingReminders(monday(10), monday(11)))
    }

    @Test
    fun `nothing is planned without an active weekday or an interval`() {
        val none =
            ReminderScheduler(
                SchedulerConfig(activeWeekdays = emptySet()),
                MockClock(monday(10)),
                MockIdle(),
                MockBusy(),
                timeZone = zone,
            )
        assertEquals(emptyList(), none.upcomingReminders(monday(10), monday(13)))
        val s = makeScheduler(monday(10))
        assertEquals(emptyList(), s.upcomingReminders(monday(10), monday(10)), "an empty range")
        assertEquals(emptyList(), s.upcomingReminders(monday(10), monday(13), limit = 0))
    }

    @Test
    fun `planning with jitter draws from a copy of the random source`() {
        fun jittered() =
            ReminderScheduler(
                SchedulerConfig(intervalJitterSeconds = 300.0),
                MockClock(monday(9, 30)),
                MockIdle(),
                MockBusy(),
                timeZone = zone,
                random = SplitMix64(42uL),
            )

        fun at(
            hour: Int,
            minute: Int,
            second: Long,
        ) = monday(hour, minute).plusSeconds(second)

        // The numbers Swift's upcomingReminders gives with SplitMix64(seed: 42), which plans on a copy of its source.
        val planned = listOf(at(10, 17, 25), at(10, 59, 1), at(11, 41, 48), at(12, 25, 15))

        val s = jittered()
        assertEquals(planned, s.upcomingReminders(monday(9, 30), monday(12, 30)))
        assertEquals(planned, s.upcomingReminders(monday(9, 30), monday(12, 30)), "a second plan draws the same")

        val twin = jittered()
        s.sessionCompleted()
        twin.sessionCompleted()
        assertEquals(at(10, 11, 36), s.nextFireDate, "planning leaves the random source where it was")
        assertEquals(twin.nextFireDate, s.nextFireDate)
    }

    @Test
    fun `tick fires the planned dates when the source copies`() {
        val clock = MockClock(monday(9, 30))
        val s =
            ReminderScheduler(
                SchedulerConfig(intervalJitterSeconds = 300.0),
                clock,
                MockIdle(),
                MockBusy(),
                timeZone = zone,
                random = SplitMix64(42uL),
            )
        val planned = s.upcomingReminders(monday(9, 30), monday(12, 30))
        assertEquals(4, planned.size)

        val fired = ArrayList<Instant>()
        while (clock.now < monday(12, 30)) {
            clock.advanceSeconds(1.0)
            if (s.tick() == SchedulerDecision.REMIND) fired.add(clock.now)
        }
        assertEquals(planned, fired)
    }
}
