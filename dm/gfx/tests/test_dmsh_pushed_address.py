#!/usr/bin/env python3
"""Which constant bank a storage buffer is traced to when a pushed address (NVN2 push constants, c[24]) and a constant of the shader's own are added, through the offline translator
(DMSH_TEST_XLATE, like the other translator tests). After mrsnicoleahall's patch 0003 for Banana Native."""
import json, os, struct, subprocess, tempfile, unittest
from pathlib import Path


def _inst(hi, lo): return struct.pack('<QQ', lo, hi)


@unittest.skipUnless(os.environ.get('DMSH_TEST_XLATE'), 'set DMSH_TEST_XLATE to the offline translator')
class PushedAddressPlusOwnConstant(unittest.TestCase):
    """A compute shader loads through [pushed buffer address + offset from its own constants]: Monster Hunter Stories 3's 7ee317abf6c8a876 reaches three of its buffers that way
    (c[24] word 84 + c1 word 0, ...). The buffer is the pushed entry's; c1 holds no address. Traced to c1, the Android build had no slot to bind (BF_NOSLOT) and the GPU never
    left the kernel's dispatch."""
    # The sum's first source is the pushed address and its second the shader's constant, as in the game's code (with the two the other way round, the rule "of two constant
    # banks, the second" already chose the pushed entry on every host)
    MOV_R5 = (0x000fe20000000f00, 1 << 54 | 0x0000000000057a02)       # R5 = c1[0]
    UR4 = (0x000fe20000000a00, 0x10 << 38 | 0x0000000000047ab9)       # UR4 = c0[0x10]: the first word of push block 1 in the layout below (AMapC0: c[24] + 0x100)
    P0 = (0x000fda0003f06070, 0x00c0060005007a0c)                     # P0 = R5 >= c3[0x18]
    LDG = (0x000ea200081e890f, 0x0000000405057981)                    # LDG.!P0 R5, [R5 + UR4]: the sum is UR4 + R5
    USE = (0x004ea200001ee000, 0x00000c05050c7593)                    # waits for the load and atomically adds its result to an image: the load stays
    # c0 layout: no push block 0, 0x20 bytes of push block 1 from 0x10, no buffer or texture slots, image handles from 0x30, 0x40 bytes
    LAYOUT = [0, 0, 0, 0x40, 0, 0, 0, 0x20]

    def sbufs(self, **extra):
        code = b''.join(_inst(*i) for i in (self.MOV_R5, self.UR4, self.P0, self.LDG, self.USE)) + _inst(0x000fea0003800000, 0x000000000000794d)
        with tempfile.TemporaryDirectory(prefix='push_addr_') as d:
            work = Path(d); (work / 'k.bin').write_bytes(code)
            job = [dict(key='k', stage='cs', arch='sm86', code=str(work / 'k.bin'), tex={}, img={}, attr={}, fout={}, local=[32, 1, 1], debug=True, nvn2_cs=self.LAYOUT, **extra)]
            (work / 'jobs.json').write_text(json.dumps(job))
            r = subprocess.run([os.environ['DMSH_TEST_XLATE'], str(work / 'jobs.json'), d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((work / 'k.res.json').exists(), r.stdout + r.stderr)
            return [(b['cb_slot'], b['cb_offset']) for b in json.loads((work / 'k.res.json').read_text())['sbufs']]

    def test_apple_job_traces_the_buffer_to_the_pushed_entry(self):
        self.assertEqual(self.sbufs(), [(24, 0x100 // 4)])

    def test_android_job_traces_the_buffer_to_the_pushed_entry(self):
        # the Vulkan build's answers (vk_android_build.py ANSWERS): its host reads the pushed bytes for bank 24 (vka_bind.c VKA_PUSH_REG)
        self.assertEqual(self.sbufs(ssbo_align=64, subgroup_size=64, gs_passthrough=False), [(24, 0x100 // 4)])




if __name__ == '__main__':
    unittest.main()
