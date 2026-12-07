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

    /**
     * A scheduler built Monday 09:30 with quiet hour 12, jitter 300 s and `SplitMix64(42)`, paused until [pausedUntil],
     * and the clock it reads.
     */
    private fun jitteredPaused(pausedUntil: Instant): Pair<ReminderScheduler, MockClock> {
        val clock = MockClock(monday(9, 30))
        val config = SchedulerConfig(quietHours = setOf(12), intervalJitterSeconds = 300.0)
        val s = ReminderScheduler(config, clock, MockIdle(), MockBusy(), timeZone = zone, random = SplitMix64(42uL))
        s.pauseUntil(pausedUntil)
        return s to clock
    }

    /** Ticks at [from] and then every second through [until]; the instants it reminded at. */
    private fun tickEverySecond(
        s: ReminderScheduler,
        clock: MockClock,
        from: Instant,
        until: Instant,
    ): List<Instant> {
        clock.now = from
        val fired = ArrayList<Instant>()
        if (s.tick() == SchedulerDecision.REMIND) fired.add(clock.now)
        while (clock.now < until) {
            clock.advanceSeconds(1.0)
            if (s.tick() == SchedulerDecision.REMIND) fired.add(clock.now)
        }
        return fired
    }

    private fun at(
        hour: Int,
        minute: Int,
        second: Long,
    ) = monday(hour, minute).plusSeconds(second)

    // Each plan runs on a twin built the same way, so the ticking scheduler's random source starts where the plan's did.
    @Test
    fun `tick run every second fires the planned dates wherever a pause ends`() {
        val inside = listOf(at(11, 51, 36), at(13, 43, 27), at(14, 23, 50), at(15, 12, 31), at(15, 54, 42))
        assertEquals(inside, jitteredPaused(monday(11, 10)).first.upcomingReminders(monday(9, 30), monday(16)))
        val (s, clock) = jitteredPaused(monday(11, 10))
        assertEquals(inside, tickEverySecond(s, clock, monday(9, 30), monday(16)), "ends inside")

        // tick draws an interval where the pause ends, at 12:10, and drops it in the quiet hour: the plan does too.
        val fired = listOf(at(13, 42, 47), at(14, 26, 14), at(15, 6, 37), at(15, 55, 18))
        assertEquals(fired, jitteredPaused(monday(12, 10)).first.upcomingReminders(monday(9, 30), monday(16)))
        val (quiet, quietClock) = jitteredPaused(monday(12, 10))
        assertEquals(fired, tickEverySecond(quiet, quietClock, monday(9, 30), monday(16)), "ends in a quiet hour")

        // A pause at or before from ends at tick's first call, at from, inside the active hours or not.
        assertEquals(fired, jitteredPaused(monday(11, 10)).first.upcomingReminders(monday(11, 20), monday(16)))
        val (before, beforeClock) = jitteredPaused(monday(11, 10))
        assertEquals(fired, tickEverySecond(before, beforeClock, monday(11, 20), monday(16)), "ends before from")
        for (from in listOf(monday(12, 10), monday(12, 20))) {
            assertEquals(
                fired,
                jitteredPaused(monday(12, 10)).first.upcomingReminders(from, monday(16)),
                "planned from $from",
            )
            val (early, earlyClock) = jitteredPaused(monday(12, 10))
            assertEquals(fired, tickEverySecond(early, earlyClock, from, monday(16)), "fired from $from")
        }
    }
}
