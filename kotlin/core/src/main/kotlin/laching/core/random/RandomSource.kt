package laching.core.random

/** A source of uniform numbers in [0, 1), injected so the scheduler's jitter replays from a seed in tests. */
public fun interface RandomSource {
    public fun nextUnit(): Double

    /**
     * A source that draws the numbers this one would draw next, without moving this one on: what Swift gets by copying
     * a struct source, so code can look ahead and leave the source where it was. Returns this source itself unless the
     * type says otherwise, as a Swift class source shares its state ([SystemRandom] has no sequence to keep): drawing
     * from that copy moves this source on, and nothing looks ahead.
     */
    public fun copy(): RandomSource = this
}

/** The platform's random numbers. */
public class SystemRandom : RandomSource {
    override fun nextUnit(): Double = kotlin.random.Random.nextDouble()
}
