#!/usr/bin/env python3
"""Ampere ALU instructions through the offline translator (dmsh_xlate, arch sm86), on registers the translator cannot fold, their result stored to shared memory so
that it is kept: BREV, and HADD2 / HMUL2 with an immediate (test_dmsh_ampere_mem.py's Pokopia class has those two on constants, a negative immediate's sign, F2FP.MERGE_C,
F2I from a half, UP2UR, MEMBAR and ERRBAR). Needs DMSH_TEST_XLATE (the translator) like the other translator tests."""
import sys, unittest, struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from test_dmsh_ampere_mem import EXIT, Translated, inst

STORE = (0x000fe8000000c800, 0x0000080609007388)   # STS.U32 [R9 * 16 + 8], R6 (unpredicated PT): the sink, R9 the thread index


def waiting(i): return (i[0] | 0x3f << 52, i[1])   # the instruction waits on every scoreboard (control bits 116..121): it reads what an S2R before it wrote
def s2r_tid(rd): return (0x000e260000002100, 0x0000000000007919 | rd << 16)   # S2R Rd, SR_TID.X (Mario Kart World's encoding, write barrier 0)


class Alu(Translated):
    def kept(self, *code, srcs=()):
        """code between S2R R9 (and each register of srcs) = the thread index and the store of R6"""
        pre = b''.join(inst(*s2r_tid(r)) for r in (9, *srcs))
        body = b''.join(inst(*waiting(i)) for i in code)
        return self.translate(pre + body + inst(*waiting(STORE)) + inst(*EXIT), shared=0x1000)


class Brev(Alu):
    BREV = (0x001e240000000000, 0x0000001300067301)   # BREV R6, R19 (Pokémon Pokopia 6e8db04c25a53d8c, whose destination is R3)

    def test_reverses_the_bits(self):
        self.assertIn('reverse_bits', self.kept(self.BREV, srcs=(19,)))


class HalfImmediate(Alu):
    """HADD2 / HMUL2 Rd, Ra, imm (form 2): the second source is the immediate at bits 32..63, not the register field at 64 that HFMA2's B uses in that form. Pokopia's
    blur 85446a6753300fc8 steps its loop with HADD2 R6, R6, 2.0h; reading R0 there, the loop never ended and the GPU hung"""
    HADD2 = (0x000fe20000000800, 0x4000400006067430)   # HADD2 R6, R6, 2, 2 (field 64 = R0)
    HMUL2 = (HADD2[0], HADD2[1] & ~0xfff | 0x432)      # HMUL2 R6, R6, 2, 2: the same fields (no game encoding met)

    def test_hadd2_adds_the_immediate(self):
        msl = self.kept(self.HADD2, srcs=(6,))
        self.assertIn('spvFAdd', msl)
        self.assertRegex(msl, r'\b2\.0\b')   # read from R0 (never written) it was 0, and the add folded away

    def test_hmul2_multiplies_by_the_immediate(self):
        msl = self.kept(self.HMUL2, srcs=(6,))
        self.assertIn('spvFMul', msl)
        self.assertRegex(msl, r'\b2\.0\b')


class Vote(Alu):
    """VOTEU (0x886) writes the uniform predicate UPd and leaves the lane predicate of that number alone; VOTE (0x806) writes the lane predicate. nvdisasm reads 0x886 as
    VOTEU.ANY UP0, P0 (CuAssembler's sm_86 records) and NAK encodes it with a uniform destination at 81..84. Yoshi and the Mysterious Book's cbd80cb96ad38a61 votes P0 into
    UP0, guards a handle's bounds mask on !UP0 and its TEX on !P0: written to P0, UP0 stayed undefined and every lane's guard became the subgroup's"""
    VOTEU = (0x000fe20000000100, 0x00000000003f7886)   # VOTEU.ANY UP0, P0 (the game's, destination register URZ)
    VOTE = (0x000fe20000000100, 0x0000000000ff7806)    # VOTE.ANY P0, P0 (destination register RZ)
    FSETP = (0x000fca0003f1d000, 0x800000141300720b)   # FSETP.NEU.FTZ.AND P0, PT, R19, -R20, PT: P0 from R19 and R20, differs across a subgroup
    MOV_P0 = (0x000fe20000000f00, 0x0000001300060202)  # @P0 MOV R6, R19: a lane guard
    UR4_0 = (0x000fe20000000000, 0x0000003f00047c82)   # UMOV UR4, URZ
    UR4_UP0 = (0x000fe20000000000, 0x0000123400040882)   # @UP0 UMOV UR4, 0x1234: a uniform guard
    MOV_UR4 = (0x000fe20000000f00, 0x0000000400067c02)   # MOV R6, UR4

    def test_voteu_writes_the_uniform_predicate(self):
        msl = self.kept(self.FSETP, self.VOTEU, self.UR4_0, self.UR4_UP0, self.MOV_UR4, srcs=(19, 20))
        self.assertIn('simd_any', msl)
        self.assertNotIn('if (false)', msl)   # an unwritten predicate reads false, so the uniform guard never held

    def test_voteu_leaves_the_lane_predicate(self):   # nothing reads UP0: the guards (the store's !P0 too) read the comparison, not the vote
        self.assertNotIn('simd_any', self.kept(self.FSETP, self.VOTEU, self.MOV_P0, srcs=(6, 19, 20)))

    def test_vote_writes_the_lane_predicate(self):
        self.assertIn('simd_any', self.kept(self.FSETP, self.VOTE, self.MOV_P0, srcs=(6, 19, 20)))


class ConstantBranchFold(Alu):
    """Constant-condition branch folding and unreachable-block pruning (Optimizer.FoldConstantBranches):
    - Ampere's guard-band cull 0x80d (AGuardCull) sets Pd = false before @Pd EXIT. Previously that leaked an unreachable `if (false) { return out; }` into SPIR-V/MSL,
      blocking dmsh_fetch.screen_varyings (BOTW Switch 2 decals, Back to the Dawn) and dmsh_reflect.far_plane / raster_facts across thousands of Switch 2 vertex shaders.
    - Constant-folded taken/untaken conditional branches also prune dead paths and dead PhiNode sources."""
    SPH_VS = struct.pack('<32I', *([0x000c0481] + [0] * 31))   # SPH v4, VertexB
    CULL_PT = (0x000fc80003fe0000, 0xc43211110000780d)         # 0x80d PT, 0xc4321111
    CULL_P0 = (0x000fe20003f06000, 0x800000000000780d)         # 0x80d P0, 0x80000000 (AGuardCull -> P0 = false)
    EXIT_P0 = (0x000fea0003800000, 0x000000000000094d)         # @P0 EXIT
    ALD_A0 = (0x001e280000000c00, 0x000080ffff007321)          # ALD.128 R0, [0x80] (in.m_0.xyzw)
    MOV_R2_R3 = (0x000fe20000000f00, 0x0000000300027202)       # MOV R2, R3 (z = w -> far_plane)
    FADD_X_W = (0x000fe20000000000, 0x0000000300047221)        # FADD R4, R0, R3
    FADD_W_NY = (0x000fe20000000000, 0x8000000103057221)       # FADD R5, R3, -R1
    FMUL_R4_HALF = (0x000fe20000400000, 0x3f00000004047820)    # FMUL R4, R4, 0.5
    FMUL_R5_HALF = (0x000fe20000400000, 0x3f00000005057820)    # FMUL R5, R5, 0.5
    MOV_R7_R3 = (0x000fe20000000f00, 0x0000000300077202)       # MOV R7, R3 (screen.w = gl_Position.w)
    AST_POS = (0x000fe80000000cff, 0x00007000ff007322)         # AST.128 [0x70], R0 (gl_Position)
    AST_LOC4 = (0x000fe80000000cff, 0x0000c004ff007322)        # AST.128 [0xc0], R4 (user(locn4))

    def test_guard_cull_dead_exit_is_pruned(self):
        import dmsh_entry, dmsh_fetch, dmsh_reflect
        ops = (self.ALD_A0, self.CULL_PT, self.CULL_P0, self.EXIT_P0,
               self.MOV_R2_R3, self.FADD_X_W, self.FADD_W_NY, self.FMUL_R4_HALF, self.FMUL_R5_HALF,
               self.MOV_R7_R3, self.AST_POS, self.AST_LOC4, EXIT)
        msl = self.translate(self.SPH_VS + b''.join(inst(*waiting(o)) for o in ops), stage='vs', reduced=True)
        single, full = dmsh_entry.vs_depth(msl)
        self.assertNotIn('if (false)', full)
        self.assertEqual(single.count('return out;'), 1)
        self.assertEqual(dmsh_fetch.screen_varyings(full), [4])
        self.assertEqual(dmsh_reflect.raster_facts('vs', single).get('far'), 1)

    @staticmethod
    def bra(pred, skip_insts):
        return (0x000fea0003800000, ((skip_insts * 4) << 34) | (pred << 12) | 0x947)

    @staticmethod
    def mov_r6(imm):
        return (0x000fe20000000f00, (imm << 32) | 0x00000000ff067802)

    def test_constant_taken_and_untaken_branches_prune_dead_paths_and_phis(self):
        # ISETP.EQ.U32.AND P0, PT, RZ, RZ, PT (true) and ISETP.NE.U32.AND P0, PT, RZ, RZ, PT (false):
        # diamond CFG writing 111 vs 222 into R6, then storing R6 to shared memory.
        p0_true = (0x000fc20003f02070, 0x000000ffff00720c)
        p0_false = (0x000fc20003f05070, 0x000000ffff00720c)
        for pred_op, live, dead in ((p0_true, '222u', '111u'), (p0_false, '111u', '222u')):
            with self.subTest(live=live):
                msl = self.kept(pred_op, self.bra(0, 2), self.mov_r6(111), self.bra(7, 1), self.mov_r6(222))
                self.assertNotIn('if (false)', msl)
                self.assertNotIn('if (true)', msl)
                self.assertIn(f'] = {live};', msl)
                self.assertNotIn(dead, msl)


if __name__ == '__main__':
    unittest.main()
