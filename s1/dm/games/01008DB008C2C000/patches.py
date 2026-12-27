"""60 fps timing of Pokémon Sword and Pokémon Shield 1.3.2 (this file is the same in both profiles: dm/tools/tests/test_sword_shield_timing.py).

The profile's fps_lock row makes the game update 60 times a second. Parts of the game still count updates as if there were 30 a second: the .bseq cutscene clock
(+2 an update), battle sequences and task lists, message speed and auto-advance, held-input repeat; and material float tracks authored for whole 30 Hz frames are
sampled between frames. Ported from nx2android (GPL-3.0, commits 7c32194d and 9fdca32d by seedds, with LaniakeaS): its code locators, and its stubs on our state page.
Its scheduler cuts are not here: the fps_lock row does that part.

Every site reads the host's word in the state page (hle_fpslock.c dm_fps_step_fold: 1 while the frame rate cap is 60) each time it runs, so at a cap of 30 or
"game owned" the original instructions run. All sites are found and checked before the first is written: one that is missing leaves the game as it was, with a [RED] line.
"""
import bisect
import struct
from array import array

import nso_asm
from loader_census import adrp, got_values, ldr64
from nso_match import Image, MatchError, _pc_relative, _relative, _signed


def adrp_add_target(img, at):
    """The address an `adrp xR, page; add xR, xR, #imm` at module offset `at` makes, or None."""
    w0, w1 = struct.unpack_from('<II', img, at)
    page = adrp(w0, at)
    if page is None or (w1 & 0xffc003ff) != (0x91000000 | (page[0] << 5) | page[0]):
        return None
    return page[1] + ((w1 >> 10) & 0xfff)


def _locate_clock_and_materials(module):
    """The .bseq sequence clock and the material float evaluator."""
    words = module.text
    # 1. .bseq sequence clock: checks 5 pause slots against FNV-1a offset basis
    # 0xcbf29ce484222645, resets a negative tick counter to 0, otherwise adds 2.
    # Counter offset moved from +0x7a0 (1.0.0) to +0x7a4 (1.3.2).
    clock_hits = []
    for start, end in module.functions.items():
        if not (0x58 <= end - start <= 0x80):
            continue
        fws = words[start // 4:end // 4]
        hreg = None
        for i in range(len(fws) - 3):
            if (fws[i] & 0xffffffe0) == 0xd284c8a0:  # movz xH, #0x2645
                h = fws[i] & 31
                if (h < 31 and fws[i + 1] == (0xf2b08440 | h)
                        and fws[i + 2] == (0xf2d39c80 | h)
                        and fws[i + 3] == (0xf2f97e40 | h)):
                    hreg = h
                    break
        if hreg is None:
            continue
        # Verify 5 consecutive 8-byte pause slot checks comparing against xH.
        pause_offs = []
        for i in range(len(fws) - 2):
            wi = fws[i]
            if (wi & 0xffc003e0) == 0xf9400000:  # ldr xR, [x0, #p]
                pr = wi & 31
                if pr < 31 and pr != hreg:
                    # cmp xR, xH follows immediately (or after the 4-word FNV load on slot 0)
                    for k in (i + 1, i + 5):
                        if (k + 1 < len(fws)
                                and fws[k] == (0xeb00001f | (hreg << 16) | (pr << 5))
                                and (fws[k + 1] & 0xff00001f) == 0x54000001):  # b.ne
                            pause_offs.append(((wi >> 10) & 0xfff) * 8)
                            break
        if len(pause_offs) != 5 or pause_offs != [pause_offs[0] + 8 * k for k in range(5)]:
            continue
        # Tail: ldr wC, [x0, #cnt]; tbnz wC, #31, reset; add wC, wC, #2; str wC, [x0, #cnt]; ret
        for i in range(len(fws) - 6):
            wl = fws[i]
            if (wl & 0xffc003e0) != 0xb9400000:
                continue
            c = wl & 31
            cnt_imm = (wl >> 10) & 0xfff
            cnt_off = cnt_imm * 4
            if c == 31 or cnt_off >= pause_offs[0]:
                continue
            wt = fws[i + 1]
            if (wt & 0xfff8001f) != (0x37f80000 | c):  # tbnz wC, #31, reset
                continue
            reset_idx = i + 1 + _signed((wt >> 5) & 0x3fff, 14)
            add_orig = 0x11000800 | (c << 5) | c
            add_new = 0x11000400 | (c << 5) | c
            if (fws[i + 2] == add_orig
                    and fws[i + 3] == (0xb9000000 | (cnt_imm << 10) | c)
                    and fws[i + 4] == 0xd65f03c0
                    and 0 <= reset_idx < len(fws) - 1
                    and fws[reset_idx] == (0xb900001f | (cnt_imm << 10))
                    and fws[reset_idx + 1] == 0xd65f03c0):
                clock_hits.append((start, ((i + 2) * 4, struct.pack('<I', add_orig).hex(),
                                           struct.pack('<I', add_new).hex(),
                                           'advance .bseq cutscenes by one 60 Hz tick per update at 60 fps')))
                break
    if len(clock_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield .bseq sequence clock, found {len(clock_hits)}')
    clock_fn, clock_cut = clock_hits[0]

    # 2. Material animation evaluator: computes frintz s9, s8 once, then selects
    # fractional vs whole frame via fcsel s0, s8, s9, eq for float and vector tracks.
    # At 60 fps, forcing whole-frame evaluation on float tracks keeps 30 Hz atlas
    # flipbooks (TranslateV0/TranslateU0) from sampling between texture rows.
    eval_hits = []
    for start, end in module.functions.items():
        if not (0x140 <= end - start <= 0x280):
            continue
        fws = words[start // 4:end // 4]
        if 0x1e25c109 not in fws:  # frintz s9, s8
            continue
        if not any((w & 0xff007fff) == 0x6d0023e9 for w in fws[:8]):  # stp d9, d8, [sp, ...] (s9 callee-saved)
            continue
        frint_idx = fws.index(0x1e25c109)
        fcsels = [
            i for i in range(frint_idx + 1, len(fws))
            if fws[i] == 0x1e290d00  # fcsel s0, s8, s9, eq
            and 0x39414288 in fws[max(frint_idx, i - 4):i]  # ldrb w8, [x20, #0x50]
            and 0x7100011f in fws[max(frint_idx, i - 4):i]  # cmp w8, #0
        ]
        if len(fcsels) != 2:
            continue
        flt_idx, vec_idx = fcsels
        flt_tail = fws[flt_idx + 1:min(flt_idx + 25, len(fws))]
        vec_tail = fws[vec_idx + 1:min(vec_idx + 25, len(fws))]
        if (0xd63f0100 in flt_tail and 0xbd005680 in flt_tail        # blr x8; str s0, [x20, #0x54]
                and 0xd63f0100 in vec_tail and 0x3d801a80 in vec_tail):  # blr x8; str q0, [x20, #0x60]
            eval_hits.append((start, (flt_idx * 4, '000d291e', '2041201e',
                                      'sample material float tracks on whole 30 Hz frames at 60 fps')))
    if len(eval_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield material evaluator, found {len(eval_hits)}')
    eval_fn, eval_cut = eval_hits[0]

    return [
        (clock_fn, [clock_cut]),
        (eval_fn, [eval_cut]),
    ]


_swsh_half_tick = struct.pack(
    '<5I',
    0x6b08013f,  # cmp w9, w8          (elapsed < duration?)
    0x7a40b820,  # ccmp w1, #0, #0, lt (if elapsed < duration, test step == 0; else Z=0)
    0x0b090129,  # add w9, w9, w9      (2 * elapsed)
    0x1a891529,  # cinc w9, w9, eq     (+1 iff elapsed < duration && step == 0)
    0x1e02fd20,  # scvtf s0, w9, #1    (convert with 1 fractional bit; t stays <= 1.0)
).hex()

_swsh_autowait_60 = struct.pack(
    '<6I',
    0x12001c49,  # and w9, w2, #0xff
    0x0b090129,  # add w9, w9, w9
    0x7103f93f,  # cmp w9, #0xfe       (cap at 254 so u8 counter > limit cannot wrap)
    0x52801fca,  # mov w10, #0xfe
    0x1a898149,  # csel w9, w10, w9, hi
    0x39028809,  # strb w9, [x0, #0xa2]
).hex()

_swsh_text_speed_tables = {
    (2, 1, 0, 0),    # 60 fps wait frames (Slow, Normal, Fast, Instant)
    (1, 0, 0, 0),    # 30 fps wait frames
    (2, 2, 2, 255),  # 60 fps CJK chars/update
    (1, 1, 1, 255),  # 60 fps Latin chars/update
    (2, 2, 4, 255),  # 30 fps CJK chars/update
    (1, 1, 3, 255),  # 30 fps Latin chars/update
}


def _swsh_branch_target(words, off):
    w = words[off // 4]
    if (w & 0x7c000000) == 0x14000000:
        return off + _signed(w & 0x3ffffff, 26) * 4
    return None


def _find_sword_shield_tasks(module):
    """Locate Sword/Shield's Task constructor, KillTask, all 22 curve evaluators, and all 5 w1-ignoring counted battle tasks."""
    words = module.text
    pointers = got_values(module.image)
    starts = sorted(module.functions)

    def fn_of(addr):
        i = bisect.bisect_right(starts, addr) - 1
        if i >= 0 and starts[i] <= addr < module.functions[starts[i]]:
            return starts[i]
        return None

    # Task::Task (0x48 bytes): zeros [x19, #0x78], [x19, #0x6d..+0x74] via stur, and [x19, #0x60..+0x6f].
    tctor_hits = []
    for start, end in module.functions.items():
        if end - start != 0x48:
            continue
        fws = words[start // 4:end // 4]
        for i in range(len(fws) - 1):
            if fws[i] == 0xf806d27f and fws[i + 1] == 0xa9067e7f and 0xf9003e7f in fws:
                tctor_hits.append((start, i * 4))
                break
    if len(tctor_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield Task constructor, found {len(tctor_hits)}')
    tctor, tctor_stur_off = tctor_hits[0]

    # Collect every Task subclass's virtual Update(this, step) at vtable slot +0x38 (symbol + 0x48).
    upd_fns = set()
    for off in range(0, module.text_end, 4):
        if _swsh_branch_target(words, off) != tctor:
            continue
        fn = fn_of(off)
        if fn is None:
            continue
        fe = module.functions[fn]
        for p in range(fn, fe - 8, 4):
            pg = adrp(words[p // 4], p)
            ld = ldr64(words[(p + 4) // 4])
            if pg and ld and pg[0] == ld[1]:
                vt = pointers.get(pg[1] + ld[2], 0)
                if vt >= module.text_end:
                    u = pointers.get(vt + 0x48, 0)
                    if 0 < u < module.text_end and u in module.functions:
                        upd_fns.add(u)

    kill_cands = {
        s for s, e in module.functions.items()
        if e - s == 0xc
        and words[s // 4] in (0x52800028, 0x320003e8)  # mov w8, #1
        and words[s // 4 + 1] == 0x3901d008            # strb w8, [x0, #0x74]
        and words[s // 4 + 2] == 0xd65f03c0            # ret
    }

    # Curve tasks: clamp elapsed += step (w1) against duration (w8), store, then scvtf s0, w9; scvtf s1, w8.
    curves = []
    kill_counts = {}
    for u in sorted(upd_fns):
        ue = module.functions[u]
        fws = words[u // 4:ue // 4]
        for j in range(min(24, len(fws) - 6)):
            if (fws[j] == 0x6b09011f                         # cmp w8, w9
                    and fws[j + 1] == 0xaa0003f3             # mov x19, x0
                    and fws[j + 2] == 0x1a89b109             # csel w9, w8, w9, lt
                    and (fws[j + 3] & 0xffc003ff) == 0xb9000009  # str w9, [x0, #elapsed]
                    and (fws[j + 4] & 0xff00001f) == 0x34000008  # cbz w8, ...
                    and fws[j + 5] == 0x1e220120             # scvtf s0, w9
                    and fws[j + 6] == 0x1e220101             # scvtf s1, w8
                    and j > 0
                    and (fws[j - 1] in (0x0b010109, 0x0b010129)
                         or (j > 1 and fws[j - 2] in (0x0b010109, 0x0b010129)))):
                curves.append((u, (j + 5) * 4))
                for k in range(len(fws)):
                    t = _swsh_branch_target(words, u + k * 4)
                    if t in kill_cands:
                        kill_counts[t] = kill_counts.get(t, 0) + 1
                break
    if len(curves) < 20 or len(kill_counts) != 1:
        raise MatchError(f'expected Sword/Shield curve tasks and unique KillTask, found {len(curves)} curves and {len(kill_counts)} KillTask')
    kill_fn, = kill_counts
    curve_set = {u for u, _ in curves}

    def reads_w1_early(fws):
        for w in fws[:25]:
            if ((w & 0xfffffc00) in (0x0b010000, 0x4b010000)      # add/sub wD, wN, w1
                    or (w & 0xffe0ffe0) == 0x2a0103e0              # mov wD, w1
                    or (w & 0x7e00001f) == 0x34000001              # cbz/cbnz w1
                    or (w & 0xffc0001f) == 0xb9000001):            # str w1, [...]
                return True
        return False

    # w1-ignoring frame-counted tasks: call KillTask, ignore w1, and increment internal frame counters (+1).
    counted = []
    for u in sorted(upd_fns - curve_set):
        ue = module.functions[u]
        fws = words[u // 4:ue // 4]
        if not any(_swsh_branch_target(words, u + k * 4) == kill_fn for k in range(len(fws))):
            continue
        if reads_w1_early(fws):
            continue
        if not any((w & 0xfffffc00) == 0x11000400 for w in fws):  # add wD, wN, #1
            continue
        w0 = int(fws[0])
        if _relative(w0) or _pc_relative(w0):
            raise MatchError(f'w1-ignoring battle task {u:#x} starts with non-position-independent word {w0:#x}')
        counted.append((u, w0))
    if len(counted) != 5:
        raise MatchError(f'expected 5 w1-ignoring frame-counted Sword/Shield battle tasks, found {len(counted)}')
    return tctor, tctor_stur_off, curves, counted


def _locate_sword_shield_ui_and_curves(module):
    """Locate Sword/Shield's native 60 fps text speed selector, auto-wait setter, menu repeat timer and 22 Task curve evaluators."""
    image = module.image
    words = module.text

    # 1. Native 60 fps text speed selector (SetTextSpeed): tail-calls the 5-word SetSpeed leaf
    #    and selects between Game Freak's own 30 fps and 60 fps wait/char tables via w2.
    set_speed_hits = [
        s for s, e in module.functions.items()
        if e - s == 0x14 and list(words[s // 4:e // 4]) == [0x39027401, 0x39029401, 0x39029002, 0x39029802, 0xd65f03c0]
    ]
    if len(set_speed_hits) != 1:
        raise MatchError(f'expected 1 MsgPrint SetSpeed leaf, found {len(set_speed_hits)}')
    set_speed = set_speed_hits[0]

    sts_hits = []
    for s, e in module.functions.items():
        if e - s < 0x80 or _swsh_branch_target(words, e - 4) != set_speed:
            continue
        fws = words[s // 4:e // 4]
        # Verify `and w8, w2, #1; mov w20, w2` and `strh w8, [x0, #0x19c]` and all 6 rodata tables.
        pair_off = None
        for i in range(len(fws) - 1):
            if fws[i] == 0x12000048 and fws[i + 1] == 0x2a0203f4:
                pair_off = i * 4
                break
        if pair_off is None or 0x79033808 not in fws:  # strh w8, [x0, #0x19c]
            continue
        tables = set()
        for off in range(s, e - 4, 4):
            tgt = adrp_add_target(image, off)
            if tgt is not None and module.text_end <= tgt <= len(image) - 16:
                tables.add(struct.unpack_from('<4I', image, tgt))
        if not _swsh_text_speed_tables <= tables:
            continue
        sts_hits.append((s, (pair_off, '48000012f403022a', '2800805234008052',
                             'select the built-in 60 fps message speed tables and wait-timer rate')))
    if len(sts_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield SetTextSpeed, found {len(sts_hits)}')
    sts_fn, sts_cut = sts_hits[0]

    # 2. MsgPrint auto-advance wait setter (SetAutoWait): double the u8 wait limit at 60 fps, capped at 254.
    autowait_hits = [
        s for s, e in module.functions.items()
        if e - s == 0x18 and list(words[s // 4:e // 4]) == [0x71000c3f, 0x5400008c, 0xb9009001, 0x39028802, 0x39028c1f, 0xd65f03c0]
    ]
    if len(autowait_hits) != 1:
        raise MatchError(f'expected 1 MsgPrint SetAutoWait, found {len(autowait_hits)}')
    autowait_fn = autowait_hits[0]
    autowait_cut = (0xc, '02880239', _swsh_autowait_60, 'double auto-advance message wait frames at 60 fps (capped at 254)')

    # 3. Held-input repeat timer constructor (10-frame delay, 3-frame interval -> 20 / 6 at 60 fps).
    mr_hits = []
    for s, e in module.functions.items():
        if e - s != 0x24:
            continue
        fws = words[s // 4:e // 4]
        if (fws[2] == 0xd2800149 and fws[3] == 0xf2c00069 and fws[5] == 0xa9002408
                and fws[6] == 0x52800148 and fws[7] == 0xb9001008 and fws[8] == 0xd65f03c0):
            mr_hits.append((s, [
                (0x8, '490180d26900c0f2', '890280d2c900c0f2', 'repeat held input after 20 updates, then every 6 at 60 fps'),
                (0x18, '48018052', '88028052', 'initialize the live input repeat countdown to 20 at 60 fps'),
            ]))
    if len(mr_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield input repeat constructor, found {len(mr_hits)}')
    mr_fn, mr_cuts = mr_hits[0]

    # 4. All 22 Task curve evaluators: sample half a tick ahead on zero-step 60 Hz updates (clamped to <= 1.0).
    _, _, curves, _ = _tasks(module)

    return [
        (sts_fn, [sts_cut]),
        (autowait_fn, [autowait_cut]),
        (mr_fn, mr_cuts),
        *[(fn, [(delta, '2001221e', _swsh_half_tick, 'sample task motion curve at clamped half ticks on zero steps')])
          for fn, delta in curves],
    ]


def _locate_sword_shield_battle_timing(module):
    """Locate Sword/Shield's battle .bseq reader, battle update task-list dispatches, Task constructor and 5 w1-ignoring battle tasks."""
    words = module.text
    starts = sorted(module.functions)

    def fn_of(addr):
        i = bisect.bisect_right(starts, addr) - 1
        if i >= 0 and starts[i] <= addr < module.functions[starts[i]]:
            return starts[i]
        return None

    # 1. Battle .bseq reader: advances its sequence twice per 30 Hz update (`bl tick; ...; b tick`).
    reader_hits = []
    for s, e in module.functions.items():
        if not (0xb0 <= e - s <= 0x120):
            continue
        fws = words[s // 4:e // 4]
        for i in range(len(fws) - 5):
            if (fws[i] & 0xfc000000) != 0x94000000 or (fws[i + 4] & 0xfc000000) != 0x14000000:
                continue
            t1 = _swsh_branch_target(words, s + i * 4)
            t2 = _swsh_branch_target(words, s + (i + 4) * 4)
            if (t1 is not None and t1 == t2 and t1 in module.functions
                    and list(words[t1 // 4:t1 // 4 + 3]) == [0x39462008, 0x34000048, 0xd65f03c0]
                    and fws[i + 1] == 0xf9400e60 and fws[i + 2] == 0xa9417bfd and fws[i + 3] == 0xf84207f3):
                reader_hits.append((s, i * 4, t1))
    if len(reader_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield battle .bseq reader, found {len(reader_hits)}')
    reader, reader_bl_off, tick = reader_hits[0]

    # 2. Battle update: sole caller of reader, dispatching all three battle task lists with `mov w1, #1`.
    upd_hits = []
    for off in range(0, module.text_end, 4):
        if (words[off // 4] & 0xfc000000) == 0x94000000 and _swsh_branch_target(words, off) == reader:
            ufn = fn_of(off)
            if ufn is not None:
                upd_hits.append(ufn)
    if len(upd_hits) != 1:
        raise MatchError(f'expected 1 Sword/Shield battle update calling reader, found {len(upd_hits)}')
    update = upd_hits[0]
    ue = module.functions[update]
    ufws = words[update // 4:ue // 4]
    toggle_off = None
    for i in range(min(10, len(ufws) - 1)):
        if ufws[i] == 0xaa0003f3 and (ufws[i + 1] & 0xfc000000) == 0x94000000:  # mov x19, x0; bl ...
            toggle_off = i * 4
            break
    if toggle_off is None:
        raise MatchError('battle update prologue mov x19, x0 not found')
    utl_sites = []
    utl_targets = set()
    for i in range(len(ufws) - 2):
        if ufws[i] == 0x320003e1 and ufws[i + 1] == 0xaa1403e0 and (ufws[i + 2] & 0xfc000000) == 0x94000000:
            t = _swsh_branch_target(words, update + (i + 2) * 4)
            if t is not None:
                utl_sites.append(i * 4)
                utl_targets.add(t)
    if len(utl_sites) != 3 or len(utl_targets) != 1:
        raise MatchError(f'expected 3 battle UpdateTaskList dispatches to one target, found {len(utl_sites)} / {len(utl_targets)}')

    # 3. Task::Task and the 5 w1-ignoring frame-counted battle tasks.
    tctor, tctor_stur_off, _, counted = _tasks(module)

    found = {
        'toggle_off': toggle_off,
        'list_offs': tuple(utl_sites),
        'reader_bl_off': reader_bl_off,
        'task_ctor_off': tctor_stur_off,
        'counted_words': tuple(w0 for _, w0 in counted),
    }
    others = {'reader': reader, 'tick': tick, 'task_ctor': tctor}
    for i, (fn, _) in enumerate(counted):
        others[f'counted_{i}'] = fn
    return update, found, others


def _battle_timing(ctx, fps_mode, scratch, base, f, others):
    fps_lo = fps_mode & 0xfff
    scr_lo = scratch & 0xfff

    # 1. Zero Task padding bytes +0x75..+0x77 in Task::Task (`stur xzr, [x19, #0x6d]` -> `str xzr, [x19, #0x70]`).
    tctor_site = others['task_ctor'] + f['task_ctor_off']
    ctx.site(tctor_site, '7fd206f8')
    ctx.put(tctor_site, [0xf9003a7f], 'zero Task padding (+0x75..+0x77) for first-tick tracking')

    # 2. Battle .bseq reader: skip the first `bl tick` at 60 fps so the tail `b tick` advances 1 tick per frame.
    reader_site = others['reader'] + f['reader_bl_off']
    tick = others['tick']
    ctx.site(reader_site, nso_asm.BL(reader_site, tick).to_bytes(4, 'little').hex())
    r_entry = ctx.here()
    ctx.emit(nso_asm.ADRP(16, ctx.here(), fps_mode))
    ctx.emit(0x39400210 | (fps_lo << 10))                   # ldrb w16, [x16, #fps_lo]
    ctx.emit(nso_asm.CBNZW(16, ctx.here(), ctx.here() + 8)) # 60 fps -> ret
    ctx.emit(nso_asm.B(ctx.here(), tick))                   # 30 fps -> tail-call tick
    ctx.emit(0xd65f03c0)                                    # ret
    ctx.put(reader_site, [nso_asm.BL(reader_site, r_entry)], 'advance battle .bseq sequence once per frame at 60 fps')

    # 3. Battle update: toggle 1-byte step parity in scratch at 60 fps (always 1 at 30 fps).
    tog_site = base + f['toggle_off']
    ctx.site(tog_site, 'f30300aa')
    tog_entry = ctx.here()
    ctx.emit(0xaa0003f3)                                    # mov x19, x0 (original)
    ctx.emit(nso_asm.ADRP(16, ctx.here(), fps_mode))
    ctx.emit(0x39400210 | (fps_lo << 10))                   # ldrb w16, [x16, #fps_lo]
    cbz_pc = ctx.here()
    ctx.emit(nso_asm.CBNZW(16, cbz_pc, cbz_pc + 24) ^ 0x01000000)  # cbz w16, mode_30
    ctx.emit(nso_asm.ADRP(17, ctx.here(), scratch))
    ctx.emit(0x39400230 | (scr_lo << 10))                   # ldrb w16, [x17, #scr_lo]
    ctx.emit(0x52000210)                                    # eor w16, w16, #1
    ctx.emit(0x39000230 | (scr_lo << 10))                   # strb w16, [x17, #scr_lo]
    ctx.emit(nso_asm.B(ctx.here(), tog_site + 4))
    # mode_30:
    ctx.emit(nso_asm.ADRP(17, ctx.here(), scratch))
    ctx.emit(0x52800030)                                    # mov w16, #1
    ctx.emit(0x39000230 | (scr_lo << 10))                   # strb w16, [x17, #scr_lo]
    ctx.emit(nso_asm.B(ctx.here(), tog_site + 4))
    ctx.put(tog_site, [nso_asm.B(tog_site, tog_entry)], 'toggle alternating 0/1 battle task step at 60 fps')

    # 4. Feed the frame's step parity (0/1 at 60 fps, always 1 at 30 fps) to all three battle task lists.
    for loff in f['list_offs']:
        lsite = base + loff
        ctx.site(lsite, 'e1030032')                         # mov w1, #1
        l_entry = ctx.here()
        ctx.emit(nso_asm.ADRP(16, ctx.here(), scratch))
        ctx.emit(0x39400201 | (scr_lo << 10))               # ldrb w1, [x16, #scr_lo]
        ctx.emit(nso_asm.B(ctx.here(), lsite + 4))
        ctx.put(lsite, [nso_asm.B(lsite, l_entry)], 'pass alternating 0/1 step to battle task list at 60 fps')

    # 5. Guard all 5 w1-ignoring frame-counted battle tasks: always run their first tick immediately on spawn
    #    (avoiding a 1-frame uninitialized pop), then run only on non-zero steps (30 Hz at 60 fps, every frame at 30 fps).
    for i, w0 in enumerate(f['counted_words']):
        fn = others[f'counted_{i}']
        ctx.site(fn, w0.to_bytes(4, 'little').hex())
        g_entry = ctx.here()
        run_pc = g_entry + 12
        skip_pc = g_entry + 28
        ctx.emit(nso_asm.CBNZW(1, ctx.here(), run_pc))      # cbnz w1, run
        ctx.emit(0x3941d410)                                # ldrb w16, [x0, #0x75]
        ctx.emit(nso_asm.CBNZW(16, ctx.here(), skip_pc))    # cbnz w16, skip
        # run:
        ctx.emit(0x52800030)                                # mov w16, #1
        ctx.emit(0x3901d410)                                # strb w16, [x0, #0x75]
        ctx.emit(w0)                                        # original first instruction
        ctx.emit(nso_asm.B(ctx.here(), fn + 4))
        # skip:
        ctx.emit(0xd65f03c0)                                # ret
        ctx.put(fn, [nso_asm.B(fn, g_entry)], 'pace w1-ignoring battle task to 30 Hz after its initial tick')


_TASKS = {}


def _tasks(module):   # both locators need them, and the search reads the whole text
    if id(module) not in _TASKS:
        _TASKS.clear()
        _TASKS[id(module)] = _find_sword_shield_tasks(module)
    return _TASKS[id(module)]


def locate(image, text_end):
    """(cuts [(offset, original, new, reason)], battle (function, offsets, other functions)); MatchError when anything is missing or not as expected."""
    module = Image(image, text_end)
    module.text = array('I', bytes(image[:text_end // 4 * 4]))
    cuts = []
    for start, fn_cuts in _locate_clock_and_materials(module) + _locate_sword_shield_ui_and_curves(module):
        targets = {start + 4 * i + r[1] for i, w in enumerate(module.text[start // 4:module.functions[start] // 4]) if (r := _relative(w))}
        for delta, old, new, why in fn_cuts:
            off, ob = start + delta, bytes.fromhex(old)
            if image[off:off + len(ob)] != ob:
                raise MatchError(f'original bytes differ at {off:#x}')
            if targets & set(range(off + 4, off + len(ob), 4)):
                raise MatchError(f'a branch goes into the middle of the cut at {off:#x}')
            if any(_pc_relative(w) for w, in struct.iter_unpack('<I', ob + bytes.fromhex(new))):
                raise MatchError(f'the cut at {off:#x} reads the PC')
            cuts.append((off, old, new, why))
    return cuts, _locate_sword_shield_battle_timing(module)


def _selectable(ctx, mode, off, old, new, why):
    """Run new at a 60 fps cap and old otherwise; every register and the flags are kept."""
    entry = ctx.here()
    olds, news = (struct.unpack(f'<{len(h) // 8}I', bytes.fromhex(h)) for h in (old, new))
    orig_pc, back = entry + 4 * (6 + len(news)), off + 4 * len(olds)
    ctx.emit(0xf81f0ff0)                                             # str x16, [sp, #-16]!
    ctx.emit(nso_asm.ADRP(16, ctx.here(), mode))
    ctx.emit(0x39400210 | (mode & 0xfff) << 10)                      # ldrb w16, [x16, #mode]
    ctx.emit(nso_asm.CBNZW(16, ctx.here(), orig_pc) ^ 0x01000000)    # cbz w16, orig_pc
    for words in (news, olds):
        ctx.emit(0xf84107f0)                                         # ldr x16, [sp], #16
        for w in words:
            ctx.emit(w)
        ctx.emit(nso_asm.B(ctx.here(), back))
    ctx.put(off, [nso_asm.B(off, entry)] + [nso_asm.NOP] * (len(olds) - 1), why)


def timing(ctx):
    ctx.limit_only = 1            # the state page, without the engine frame step or its present mode
    mode, scratch = ctx.state + 4, ctx.state + 8
    try:
        cuts, (base, found, others) = locate(*ctx.original())
        sites = [(off, old) for off, old, _, _ in cuts]
        sites += [(others['task_ctor'] + found['task_ctor_off'], '7fd206f8'), (base + found['toggle_off'], 'f30300aa')]
        sites += [(base + o, 'e1030032') for o in found['list_offs']]
        sites += [(others[f'counted_{i}'], w.to_bytes(4, 'little').hex()) for i, w in enumerate(found['counted_words'])]
        reader = others['reader'] + found['reader_bl_off']
        sites.append((reader, nso_asm.BL(reader, others['tick']).to_bytes(4, 'little').hex()))
        for off, old in sites:
            ctx.site(off, old)
    except (MatchError, AssertionError) as e:
        print(f'[RED] main: 60 fps timing of Sword and Shield not applied: {e}')
        return
    for cut in cuts:
        _selectable(ctx, mode, *cut)
    _battle_timing(ctx, mode, scratch, base, found, others)
    print(f'main: 60 fps timing of Sword and Shield: {len(sites)} sites follow the frame rate cap')


FRAME_STEP = {
    'a3b75bcd3311385aeed67fbeeb79cbb7': timing,   # Sword 1.3.2
    'a16802625e7826bf83b6f9708e475b91': timing,   # Shield 1.3.2
}
