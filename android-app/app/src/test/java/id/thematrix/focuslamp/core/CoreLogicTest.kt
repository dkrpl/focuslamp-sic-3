package id.thematrix.focuslamp.core

import org.junit.Assert.assertTrue
import org.junit.Test

/** Dijalankan Android Studio: klik kanan folder test → Run Tests. */
class CoreLogicTest {
    @Test
    fun logikaIntiSamaDenganServer() {
        val text = javaClass.classLoader!!.getResource("stat_cases.txt")!!.readText()
        val (today, cases) = parseCases(text.lines())
        assertTrue("Ada cek logika inti yang gagal (lihat output)", runCoreSelfTest(cases, today))
    }
}
