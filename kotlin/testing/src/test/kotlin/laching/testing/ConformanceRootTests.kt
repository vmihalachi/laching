package laching.testing

import kotlinx.serialization.json.JsonObject
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class ConformanceRootTests {
    @Test
    fun `finds the conformance folder above the module`() {
        val root = ConformanceRoot.find()
        assertEquals("conformance", root.fileName.toString())
        val vectors = ConformanceRoot.files("scheduler")
        assertTrue(vectors.isNotEmpty())
        assertTrue(vectors.all { it.fileName.toString().endsWith(".json") })
        assertTrue(ConformanceRoot.load(vectors.first()) is JsonObject)
    }

    @Test
    fun `the mocks do what tests need`() {
        val clock = MockClock(java.time.Instant.EPOCH)
        clock.advanceMinutes(2.0)
        assertEquals(120L, clock.now.epochSecond)
        val random = ScriptedRandom(listOf(0.25, 0.75))
        assertEquals(0.25, random.nextUnit())
        assertEquals(0.75, random.nextUnit())
        assertEquals(2, random.reads)
    }

    @Test
    fun `a scripted random's copy reads on from its place and leaves it be`() {
        val random = ScriptedRandom(listOf(0.25, 0.5, 0.75))
        random.nextUnit()
        val copy = random.copy()
        assertEquals(listOf(0.5, 0.75, 0.75), List(3) { copy.nextUnit() })
        assertEquals(1, random.reads)
        assertEquals(0.5, random.nextUnit())
    }

    @Test
    fun `a scripted random's copy keeps its own values`() {
        val values = mutableListOf(0.25, 0.5)
        val copy = ScriptedRandom(values).copy()
        values[0] = 0.9
        assertEquals(0.25, copy.nextUnit())
    }

    @Test
    fun `a scripted random needs a value`() {
        val error = assertFailsWith<IllegalArgumentException> { ScriptedRandom(emptyList()) }
        assertEquals("ScriptedRandom needs at least one value", error.message)
    }
}
