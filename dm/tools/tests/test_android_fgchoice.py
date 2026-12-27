"""Frame generation's choice (FrameGenChoice.java with FrameGenChoiceJvmTest): Off, ZeroFG or LSFG, the host's switches for each and the move from the older on / off
switch; and its wiring: the launcher passes the choice at a game's start, the in-game panel changes it live. The JVM part is skipped without a JDK."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
JAVA = REPO / 'android/app/src/main/java/dev/nxnative/android'
TEST = REPO / 'android/app/src/jvmtest/java/dev/nxnative/android/FrameGenChoiceJvmTest.java'


class FrameGenChoice(unittest.TestCase):
    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'no JDK')
    def test_jvm(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(['javac', '-Xlint:all', '-Werror', '-encoding', 'UTF-8', '-d', d, str(JAVA / 'FrameGenChoice.java'), str(TEST)], check=True, capture_output=True, text=True)
            r = subprocess.run(['java', '-cp', d, 'dev.nxnative.android.FrameGenChoiceJvmTest'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(r.stdout.startswith('ok'), r.stdout)

    def test_wiring(self):
        t = (JAVA / 'Lsfg.java').read_text(encoding='utf-8')
        self.assertIn('env.addAll(FrameGenChoice.env(generator(c, titleId)));', t)
        self.assertLess(t.index('Native.frameGenBackendSet(g)'), t.index('Native.frameGenSet(enabled'))   # the generator before on / off
        self.assertIn('needsDll(c, titleId)) ((MainActivity) c).pickLosslessDll();', t)
        for shim in ('android/app/src/main/cpp/nxlaunch.c', 's1/android/app/src/main/cpp/nxlaunch.c'):
            s = (REPO / shim).read_text(encoding='utf-8')
            self.assertIn('Native_frameGenBackend(', s)
            self.assertIn('Native_frameGenBackendSet(', s)


if __name__ == '__main__':
    unittest.main()
