"""Pokémon Sword and Shield's 60 fps timing (dm/games/0100ABF008968000/patches.py): the code locators on made-up modules (nx2android's), and what the stubs emit."""
import importlib.util
import struct
import sys
import types
import unittest
from array import array
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
from nso_asm import ADDI, ADRP, B, BL, CBNZW, LDRX  # noqa: E402
from nso_match import Image, MatchError  # noqa: E402

FILES = [REPO / f'dm/games/{g}/patches.py' for g in ('0100ABF008968000', '01008DB008C2C000')]
spec = importlib.util.spec_from_file_location('swsh', FILES[0])
swsh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(swsh)


def clock_img(*, cnt_off=0x7a4, bad_periods=False, bad_clock_step=False, bad_eval_save=False, split_vtable=False):
    img = bytearray(0x6000)
    te = 0x3000
    struct.pack_into('<I', img, 4, 0x20); img[0x20:0x24] = b'MOD0'
    # Relocated data in [0x3000..0x6000): GOT slots, scheduler vtable, period table, app vtable, ELF dynamic + RELA
    vtable_va = 0x3200
    table_va = 0x3280
    app_vtable_va = 0x3300
    got_vtable = 0x3100
    got_table = 0x3108
    setter_va = 0x200
    store_va = 0x240
    pres_va = 0x280
    upd_va = 0x2a0
    ctor_va = 0x300
    clock_va = 0x600
    eval_va = 0x700

    # Period table
    p0, p1 = (16_666_667, 33_333_334) if not bad_periods else (16_666_667, 16_666_667)
    struct.pack_into('<QQ', img, table_va, p0, p1)

    # Scheduler setter & store
    setter_ws = [ADRP(8, setter_va, got_table), LDRX(8, 8, (got_table & 0xfff) // 8)]
    img[setter_va:setter_va + 8] = struct.pack('<2I', *setter_ws)
    img[setter_va + 8:setter_va + 24] = bytes.fromhex('02d962f8 080040f9 030940f9 60001fd6')
    img[store_va:store_va + 12] = bytes.fromhex('08d0218b 020900f9 c0035fd6')

    # Presentation and update setters (0x18 bytes each)
    img[pres_va:pres_va + 0x18] = struct.pack('<6I', 0xf940a000, 0xf9400008, 0xf9400503, 0x320003e2, 0x2a1f03e1, 0xd61f0060)
    img[upd_va:upd_va + 0x18] = struct.pack('<6I', 0xf940a000, 0xf9400008, 0xf9400503, 0x320003e1, 0x320003e2, 0xd61f0060)

    # Scheduler constructor (0x200 bytes)
    ctor_ws = [0xd503201f] * (0x200 // 4)
    ctor_ws[0x40] = 0x52940ac9   # movz w9, #0xa056
    ctor_ws[0x41] = 0x72a03f89   # movk w9, #0x1fc, lsl #16
    ctor_ws[0x44] = 0xa912267f   # stp xzr, x9, [x19, #0x120]
    ctor_ws[0x45] = 0xa913267f   # stp xzr, x9, [x19, #0x130]
    ctor_ws[0x46] = 0x91046269   # add x9, x19, #0x118
    ctor_ws[0x47] = 0xf900a269   # str x9, [x19, #0x140]
    ctor_ws[0x48] = ADRP(9, ctor_va + 0x48 * 4, got_vtable)
    ctor_ws[0x49] = LDRX(9, 9, (got_vtable & 0xfff) // 8)
    ctor_ws[0x4a] = 0x91004129   # add x9, x9, #0x10
    ctor_ws[-1] = 0xd65f03c0
    img[ctor_va:ctor_va + 0x200] = struct.pack(f'<{len(ctor_ws)}I', *ctor_ws)

    # .bseq sequence clock (0x68 bytes)
    cnt_imm = cnt_off // 4
    clock_ws = [
        0xf943d409, 0xd284c8a8, 0xf2b08448, 0xf2d39c88, 0xf2f97e48, 0xeb08013f, 0x54000221,
        0xf943d809, 0xeb08013f, 0x540001c1,
        0xf943dc09, 0xeb08013f, 0x54000161,
        0xf943e009, 0xeb08013f, 0x54000101,
        0xf943e409, 0xeb08013f, 0x540000a1,
        0xb9400008 | (cnt_imm << 10),
        0x37f80088,                                              # tbnz w8, #31, +0x10 (reset)
        0x11000408 if bad_clock_step else 0x11000908,            # add w8, w8, #2 (or #1)
        0xb9000008 | (cnt_imm << 10),
        0xd65f03c0,
        0xb900001f | (cnt_imm << 10),
        0xd65f03c0,
    ]
    img[clock_va:clock_va + 0x68] = struct.pack(f'<{len(clock_ws)}I', *clock_ws)

    # Material evaluator (0x1e4 bytes)
    eval_ws = [0xd503201f] * (0x1e4 // 4)
    eval_ws[0] = 0xd503201f if bad_eval_save else 0x6dbc23e9       # stp d9, d8, [sp, #-0x40]!
    eval_ws[0x31] = 0x1e25c109                                   # frintz s9, s8
    eval_ws[0x37] = 0x39414288                                   # ldrb w8, [x20, #0x50]
    eval_ws[0x39] = 0x7100011f                                   # cmp w8, #0
    eval_ws[0x3b] = 0x1e290d00                                   # fcsel s0, s8, s9, eq
    eval_ws[0x4e] = 0xd63f0100                                   # blr x8
    eval_ws[0x4f] = 0xbd005680                                   # str s0, [x20, #0x54]
    eval_ws[0x58] = 0x39414288
    eval_ws[0x5a] = 0x7100011f
    eval_ws[0x5c] = 0x1e290d00
    eval_ws[0x6f] = 0xd63f0100
    eval_ws[0x70] = 0x3d801a80                                   # str q0, [x20, #0x60]
    eval_ws[-1] = 0xd65f03c0
    img[eval_va:eval_va + 0x1e4] = struct.pack(f'<{len(eval_ws)}I', *eval_ws)

    # R_AARCH64_RELATIVE (1027) entries for GOT and vtables
    relas = [
        (got_vtable, vtable_va),
        (got_table, table_va),
        (vtable_va + 0x18, setter_va),
        (vtable_va + 0x20, store_va),
        (app_vtable_va, upd_va),
        (app_vtable_va + (0x18 if split_vtable else 8), pres_va),
    ]
    rela_va = 0x3500
    for i, (off, addend) in enumerate(relas):
        struct.pack_into('<QQq', img, rela_va + i * 24, off, 1027, addend)
    dyn_va = 0x3400
    dyn_entries = [(7, rela_va), (8, len(relas) * 24), (9, 24), (0, 0)]
    for i, (tag, val) in enumerate(dyn_entries):
        struct.pack_into('<QQ', img, dyn_va + i * 16, tag, val)

    # Minimal .eh_frame_hdr + CIE + FDEs for all 5 functions + setter/store
    fns = [(setter_va, 0x20), (store_va, 0x10), (pres_va, 0x18), (upd_va, 0x18),
           (ctor_va, 0x200), (clock_va, 0x68), (eval_va, 0x1e4)]
    eh_hdr, cie_va = 0x3800, 0x3900
    img[eh_hdr:eh_hdr + 4] = bytes((1, 0x1b, 3, 0x3b))
    struct.pack_into('<iI', img, eh_hdr + 4, cie_va - (eh_hdr + 4), len(fns))
    struct.pack_into('<II', img, cie_va, 16, 0)
    img[cie_va + 8:cie_va + 17] = b'\x01zR\0\x04\x78\x1e\x01\x1b'
    for i, (start, size) in enumerate(fns):
        fde = cie_va + 0x40 + i * 0x20
        struct.pack_into('<IIiI', img, fde, 16, (fde + 4) - cie_va, start - (fde + 8), size)
        struct.pack_into('<ii', img, eh_hdr + 12 + i * 8, start - eh_hdr, fde - eh_hdr)
    struct.pack_into('<iiiii', img, 0x24, dyn_va - 0x20, 0, 0, eh_hdr - 0x20, eh_hdr + 12 + len(fns) * 8 - 0x20)
    return img, te


def battle_img(*, bad_table=False, bad_autowait=False, bad_reader=False, drop_counted=False, drop_utl=False):
    img = bytearray(0x14000)
    te = 0xc000
    struct.pack_into('<I', img, 4, 0x20); img[0x20:0x24] = b'MOD0'
    fns = []
    relas = []
    cur = 0x200

    def add_fn(words):
        nonlocal cur
        start = cur
        img[start:start + len(words) * 4] = struct.pack(f'<{len(words)}I', *words)
        fns.append((start, len(words) * 4))
        cur += (len(words) * 4 + 0xf) & ~0xf
        return start

    # 1. SetSpeed (0x14) + SetAutoWait (0x18) + SetTextSpeed (0xb0) with 6 rodata speed tables
    set_speed = add_fn([0x39027401, 0x39029401, 0x39029002, 0x39029802, 0xd65f03c0])
    autowait = add_fn([
        0x71000c3f, 0x5400008c, 0xb9009001,
        0x39028801 if bad_autowait else 0x39028802,
        0x39028c1f, 0xd65f03c0,
    ])
    tables = [
        (2, 1, 0, 0), (1, 0, 0, 0),
        (2, 2, 2, 255), (1, 1, 1, 255),
        (2, 2, 4, 255), (1, 1, 3, 99 if bad_table else 255),
    ]
    tab_base = 0xc200
    for i, vals in enumerate(tables):
        struct.pack_into('<4I', img, tab_base + i * 0x20, *vals)
    sts_va = cur
    sts_ws = [0xd503201f] * (0xb0 // 4)
    sts_ws[4] = 0x12000048   # and w8, w2, #1
    sts_ws[5] = 0x2a0203f4   # mov w20, w2
    sts_ws[8] = 0x79033808   # strh w8, [x0, #0x19c]
    for i in range(6):
        pc = sts_va + (10 + i * 2) * 4
        tgt = tab_base + i * 0x20
        sts_ws[10 + i * 2] = ADRP(9, pc, tgt)
        sts_ws[11 + i * 2] = ADDI(9, 9, tgt & 0xfff)
    sts_ws[-1] = B(sts_va + 0xac, set_speed)
    sts = add_fn(sts_ws)

    # 2. menu_repeat (0x24)
    mr = add_fn([0xd503201f, 0xd503201f, 0xd2800149, 0xf2c00069, 0xd503201f, 0xa9002408, 0x52800148, 0xb9001008, 0xd65f03c0])

    # 3. tick (0x20) + battle .bseq reader (0xdc) + UpdateTaskList (0x20) + battle_update (0x200)
    tick = add_fn([0x39462008, 0x34000048, 0xd65f03c0, 0xd65f03c0])
    other_fn = add_fn([0xd65f03c0])
    reader_va = cur
    reader_ws = [0xd503201f] * (0xdc // 4)
    reader_ws[0x2e] = BL(reader_va + 0xb8, other_fn if bad_reader else tick)
    reader_ws[0x2f] = 0xf9400e60
    reader_ws[0x30] = 0xa9417bfd
    reader_ws[0x31] = 0xf84207f3
    reader_ws[0x32] = B(reader_va + 0xc8, tick)
    reader_ws[-1] = 0xd65f03c0
    reader = add_fn(reader_ws)

    utl = add_fn([0xd65f03c0])
    upd_va = cur
    upd_ws = [0xd503201f] * (0x200 // 4)
    upd_ws[5] = 0xaa0003f3                                # mov x19, x0 (+0x14)
    upd_ws[6] = BL(upd_va + 0x18, other_fn)
    upd_ws[0x17] = BL(upd_va + 0x5c, reader)
    list_slots = (0x1f, 0x35) if drop_utl else (0x1f, 0x35, 0x75)
    for s in list_slots:
        upd_ws[s] = 0x320003e1                            # mov w1, #1
        upd_ws[s + 1] = 0xaa1403e0                        # mov x0, x20
        upd_ws[s + 2] = BL(upd_va + (s + 2) * 4, utl)
    upd_ws[-1] = 0xd65f03c0
    upd = add_fn(upd_ws)

    # 4. Task::Task (0x48), KillTask (0xc), 20 curve tasks, 1 w1-aware non-curve task, 1 polling task, 5 counted tasks
    tctor = add_fn([0xd503201f] * 5 + [0xf9003e7f, 0xd503201f, 0xd503201f, 0xf806d27f, 0xa9067e7f] + [0xd503201f] * 7 + [0xd65f03c0])
    kill_fn = add_fn([0x52800028, 0x3901d008, 0xd65f03c0])

    got_cur = 0xc400
    vt_cur = 0xc800

    def add_subclass(upd_target):
        nonlocal got_cur, vt_cur
        got_va, vt_va = got_cur, vt_cur
        got_cur += 8; vt_cur += 0x60
        relas.append((got_va, vt_va))
        relas.append((vt_va + 0x48, upd_target))
        c_va = cur
        add_fn([
            BL(c_va, tctor),
            ADRP(8, c_va + 4, got_va),
            LDRX(8, 8, (got_va & 0xfff) // 8),
            0xd65f03c0,
        ])

    curve_fns = []
    for _ in range(20):
        c_va = cur
        c_fn = add_fn([
            0x0b010129,          # add w9, w9, w1
            0x6b09011f,          # cmp w8, w9
            0xaa0003f3,          # mov x19, x0
            0x1a89b109,          # csel w9, w8, w9, lt
            0xb9012809,          # str w9, [x0, #0x128]
            0x34000088,          # cbz w8, +16
            0x1e220120,          # scvtf s0, w9 (+0x18)
            0x1e220101,          # scvtf s1, w8
            BL(c_va + 0x20, kill_fn),
            0xd65f03c0,
        ])
        curve_fns.append(c_fn)
        add_subclass(c_fn)

    # w1-aware non-curve task (must NOT be selected as counted)
    w1_aware = add_fn([0x0b010108, B(cur + 4, kill_fn)])
    add_subclass(w1_aware)
    # animation-polling task without add #1 (must NOT be selected as counted)
    poller = add_fn([0xa9be4ff4, B(cur + 4, kill_fn)])
    add_subclass(poller)

    # 5 w1-ignoring frame-counted battle tasks
    counted_w0s = (0xd100c3ff, 0xd10183ff, 0xb9408008, 0x6db82beb, 0x6db82beb)
    counted_fns = []
    for w0 in (counted_w0s[:4] if drop_counted else counted_w0s):
        cf = add_fn([w0, 0x11000508, B(cur + 8, kill_fn)])
        counted_fns.append(cf)
        add_subclass(cf)

    # ELF dynamic + RELA + .eh_frame_hdr
    rela_va = 0xd800
    for i, (off, addend) in enumerate(relas):
        struct.pack_into('<QQq', img, rela_va + i * 24, off, 1027, addend)
    dyn_va = 0xd700
    for i, (tag, val) in enumerate([(7, rela_va), (8, len(relas) * 24), (9, 24), (0, 0)]):
        struct.pack_into('<QQ', img, dyn_va + i * 16, tag, val)

    eh_hdr, cie_va = 0x10000, 0x10400
    img[eh_hdr:eh_hdr + 4] = bytes((1, 0x1b, 3, 0x3b))
    struct.pack_into('<iI', img, eh_hdr + 4, cie_va - (eh_hdr + 4), len(fns))
    struct.pack_into('<II', img, cie_va, 16, 0)
    img[cie_va + 8:cie_va + 17] = b'\x01zR\0\x04\x78\x1e\x01\x1b'
    for i, (start, size) in enumerate(fns):
        fde = cie_va + 0x40 + i * 0x20
        struct.pack_into('<IIiI', img, fde, 16, (fde + 4) - cie_va, start - (fde + 8), size)
        struct.pack_into('<ii', img, eh_hdr + 12 + i * 8, start - eh_hdr, fde - eh_hdr)
    struct.pack_into('<iiiii', img, 0x24, dyn_va - 0x20, 0, 0, eh_hdr - 0x20, eh_hdr + 12 + len(fns) * 8 - 0x20)
    return img, te, {'sts': sts, 'autowait': autowait, 'mr': mr, 'curves': curve_fns,
                     'upd': upd, 'reader': reader, 'tick': tick, 'tctor': tctor, 'counted': counted_fns}



def module(img, te):
    m = Image(bytes(img), te)
    m.text = array('I', bytes(img[:te]))
    return m


def flat(entries): return {s + d: (o, n) for s, cuts in entries for d, o, n, _ in cuts}


class SwordShieldTiming(unittest.TestCase):
    def test_both_profiles_have_the_same_file(self):
        self.assertEqual(FILES[0].read_bytes(), FILES[1].read_bytes())
        for p in FILES:
            game = (p.parent / 'game.tsv').read_text(encoding='utf-8')
            self.assertEqual(sum(b in game for b in swsh.FRAME_STEP), 1)

    def test_clock_and_materials(self):
        for cnt in (0x7a0, 0x7a4):
            got = flat(swsh._locate_clock_and_materials(module(*clock_img(cnt_off=cnt))))
            self.assertEqual(got, {0x654: ('08090011', '08050011'), 0x700 + 0x3b * 4: ('000d291e', '2041201e')})
        for bad in ({'bad_clock_step': True}, {'bad_eval_save': True}):
            with self.assertRaises(MatchError): swsh._locate_clock_and_materials(module(*clock_img(**bad)))

    def test_text_input_curves_and_battle(self):
        img, te, info = battle_img()
        m = module(img, te)
        got = flat(swsh._locate_sword_shield_ui_and_curves(m))
        self.assertEqual(len(got), 24)
        self.assertEqual(got[info['sts'] + 0x10], ('48000012f403022a', '2800805234008052'))
        self.assertEqual(got[info['mr'] + 0x18], ('48018052', '88028052'))
        for c in info['curves']: self.assertEqual(got[c + 0x18][0], '2001221e')
        base, found, others = swsh._locate_sword_shield_battle_timing(m)
        self.assertEqual((base, others['reader'], others['tick'], others['task_ctor']), (info['upd'], info['reader'], info['tick'], info['tctor']))
        self.assertEqual([others[f'counted_{i}'] for i in range(5)], info['counted'])
        for bad in ({'bad_table': True}, {'bad_autowait': True}, {'drop_counted': True}):
            with self.assertRaises(MatchError): swsh._locate_sword_shield_ui_and_curves(module(*battle_img(**bad)[:2]))
        for bad in ({'bad_reader': True}, {'drop_utl': True}, {'drop_counted': True}):
            with self.assertRaises(MatchError): swsh._locate_sword_shield_battle_timing(module(*battle_img(**bad)[:2]))

    def ctx(self, img, te):
        words, puts = [], []
        entry = 0x800000
        def site(off, old): assert bytes(img[off:off + len(old) // 2]).hex() == old
        return types.SimpleNamespace(state=0x9000000, limit_only=0, here=lambda: entry + 4 * len(words), emit=words.append, site=site,
                                     put=lambda off, ws, why: puts.append((off, ws)), original=lambda: (bytes(img), te)), words, puts, entry

    def test_nothing_is_written_when_a_site_is_missing(self):
        ctx, words, puts, _ = self.ctx(*battle_img()[:2])   # no cutscene clock in it
        swsh.timing(ctx)
        self.assertEqual((ctx.limit_only, words, puts), (1, [], []))

    def test_all_sites(self):
        img, te, info = battle_img()
        keep = swsh._locate_clock_and_materials
        swsh._locate_clock_and_materials = lambda m: []
        try:
            ctx, words, puts, entry = self.ctx(img, te)
            swsh.timing(ctx)
        finally: swsh._locate_clock_and_materials = keep
        self.assertEqual(len(puts), 24 + 11)
        self.assertEqual(len({p[0] for p in puts}), 35)
        # the first cut (SetTextSpeed): mode byte at state + 4, 60 fps words, then the original ones, both back after the cut
        off = info['sts'] + 0x10
        self.assertEqual(puts[0], (off, [B(off, entry), 0xd503201f]))
        self.assertEqual(words[:6], [0xf81f0ff0, ADRP(16, entry + 4, 0x9000000), 0x39401210, CBNZW(16, entry + 12, entry + 32) ^ 0x01000000, 0xf84107f0, 0x52800028])
        self.assertEqual(words[7:12], [B(entry + 28, off + 8), 0xf84107f0, 0x12000048, 0x2a0203f4, B(entry + 44, off + 8)])
        # the reader's stub: return at 60, tail-call tick at 30
        r = next((ws[0] - 0x94000000) * 4 + o for o, ws in puts if o == info['reader'] + 0xb8)
        i = (r - entry) // 4
        self.assertEqual(words[i + 1:i + 5], [0x39401210, CBNZW(16, r + 8, r + 16), B(r + 12, info['tick']), 0xd65f03c0])
        self.assertIn((info['tctor'] + 0x20, [0xf9003a7f]), puts)


if __name__ == '__main__': unittest.main()
