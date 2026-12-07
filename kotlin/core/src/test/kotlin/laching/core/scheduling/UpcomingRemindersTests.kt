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

    /** A scheduler built at [built] with jitter 300 s and `SplitMix64(42)`, and the clock it reads. */
    private fun jitteredAt(
        built: Instant,
        quietHours: Set<Int> = emptySet(),
    ): Pair<ReminderScheduler, MockClock> {
        val clock = MockClock(built)
        val config = SchedulerConfig(quietHours = quietHours, intervalJitterSeconds = 300.0)
        val s = ReminderScheduler(config, clock, MockIdle(), MockBusy(), timeZone = zone, random = SplitMix64(42uL))
        return s to clock
    }

    /** Ticks at [from] and then every second through [until]; the instants it reminded at, from [from] on. */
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

    /** Ticks only at [dates]; the ones it reminded at. */
    private fun tickAt(
        s: ReminderScheduler,
        clock: MockClock,
        dates: List<Instant>,
    ): List<Instant> =
        dates.filter {
            clock.now = it
            s.tick() == SchedulerDecision.REMIND
        }

    private fun at(
        hour: Int,
        minute: Int,
        second: Long,
    ) = monday(hour, minute).plusSeconds(second)

    @Test
    fun `tick run every second fires the planned dates when the source copies`() {
        val (s, clock) = jitteredAt(monday(9, 30))
        val planned = s.upcomingReminders(monday(9, 30), monday(12, 30))
        assertEquals(4, planned.size)
        assertEquals(planned, tickEverySecond(s, clock, monday(9, 30), monday(12, 30)))

        val (quiet, quietClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
        val acrossQuiet = quiet.upcomingReminders(monday(9, 30), monday(16))
        assertEquals(
            listOf(
                at(10, 17, 25),
                at(10, 59, 1),
                at(11, 41, 48),
                at(13, 40, 23),
                at(14, 29, 4),
                at(15, 11, 15),
                at(15, 59, 15),
            ),
            acrossQuiet,
        )
        assertEquals(acrossQuiet, tickEverySecond(quiet, quietClock, monday(9, 30), monday(16)), "across a quiet hour")

        val (early, earlyClock) = jitteredAt(monday(8))
        assertEquals(null, early.nextFireDate)
        val fromNine = early.upcomingReminders(monday(9), monday(12))
        assertEquals(fromNine, tickEverySecond(early, earlyClock, monday(9), monday(12)), "from no next fire date")
    }

    @Test
    fun `tick run every second fires the planned dates only if a pause ends inside the active hours`() {
        val (inside, insideClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
        inside.pauseUntil(monday(11, 10))
        val afterInside = inside.upcomingReminders(monday(9, 30), monday(16))
        val pausedTo1110 = listOf(at(11, 51, 36), at(13, 43, 27), at(14, 23, 50), at(15, 12, 31), at(15, 54, 42))
        assertEquals(pausedTo1110, afterInside)
        assertEquals(afterInside, tickEverySecond(inside, insideClock, monday(9, 30), monday(16)), "ends inside")

        // tick draws an interval when the pause ends at 12:10 and drops it in the quiet hour; the plan draws none.
        val (quiet, quietClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
        quiet.pauseUntil(monday(12, 10))
        val planned = quiet.upcomingReminders(monday(9, 30), monday(16))
        assertEquals(listOf(at(13, 41, 36), at(14, 24, 23), at(15, 7, 50), at(15, 48, 13)), planned)
        assertEquals(
            listOf(at(13, 42, 47), at(14, 26, 14), at(15, 6, 37), at(15, 55, 18)),
            tickEverySecond(quiet, quietClock, monday(9, 30), monday(16)),
            "ends in a quiet hour",
        )

        // A pause at or before from ends at tick's first call, at from: inside the active hours, the planned dates;
        // in the quiet hour, the same divergence.
        val (before, beforeClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
        before.pauseUntil(monday(11, 10))
        val fromActive = before.upcomingReminders(monday(11, 20), monday(16))
        assertEquals(listOf(at(13, 42, 47), at(14, 26, 14), at(15, 6, 37), at(15, 55, 18)), fromActive)
        assertEquals(fromActive, tickEverySecond(before, beforeClock, monday(11, 20), monday(16)), "ends before from")
        for (from in listOf(monday(12, 10), monday(12, 20))) {
            val (early, earlyClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
            early.pauseUntil(monday(12, 10))
            assertEquals(planned, early.upcomingReminders(from, monday(16)), "planned from $from")
            assertEquals(
                listOf(at(13, 42, 47), at(14, 26, 14), at(15, 6, 37), at(15, 55, 18)),
                tickEverySecond(early, earlyClock, from, monday(16)),
                "fired from $from",
            )
        }
    }

    @Test
    fun `tick run only at the planned dates drifts from them`() {
        val (quiet, quietClock) = jitteredAt(monday(9, 30), quietHours = setOf(12))
        val acrossQuiet = quiet.upcomingReminders(monday(9, 30), monday(16))
        assertEquals(acrossQuiet - at(15, 11, 15), tickAt(quiet, quietClock, acrossQuiet), "across a quiet hour")

        val (early, earlyClock) = jitteredAt(monday(8))
        val fromNine = early.upcomingReminders(monday(9), monday(12))
        assertEquals(listOf(at(9, 47, 25), at(10, 29, 1), at(11, 11, 48), at(11, 55, 15)), fromNine)
        val fired = tickAt(early, earlyClock, fromNine)
        assertEquals(listOf(at(11, 11, 48), at(11, 55, 15)), fired, "from no next fire date")
    }
}
