// The Witcher 3 Remastered (040012F028BC2000): the eye adaptation's history after the output changes size (handheld to docked and back).
// The game keeps the last frame's brightness in textures of its own (RTN_LuminanceSimple*) and makes them again with its render targets, then blends the new brightness with what
// they hold. A player saw the scene white for a moment after docked -> handheld, with the HUD right. That these textures' first content is the cause was read in the executable
// (main+0x3a9820), not seen on a phone. WORKAROUND: the game's own ForceInstantAdaptation (its value's byte, main+0xb91fc51) is on for the second after a size change, so that the
// history is written before it is read. Only for the build it was found in.
#ifndef W3_ADAPT_H
#define W3_ADAPT_H
#include <stdint.h>
#include <string.h>
#define W3_ADAPT_BUILD "e0df3f754b88def75996b4d3fa50303b"
#define W3_ADAPT_GOT 0x38df6c0u    // the game's pointer to the setting's object
#define W3_ADAPT_OBJ 0xb91fc28u
#define W3_ADAPT_FRAMES 30
static struct { int w, h, left; volatile uint8_t *on; } g_w3a;
static uint8_t *w3_adapt_base(void) {
    for (int i = 0; i < g_nmod; i++) if (!g_mod[i].nro && !strcmp(g_mod[i].name, "main")) return strcmp(g_mod[i].build_id, W3_ADAPT_BUILD) ? NULL : (uint8_t *)g_mod[i].base;
    return NULL;
}
// nvnWindowInitialize: the swap chain's size
static void w3_adapt_window(int w, int h) {
    int was = g_w3a.w, same = was == w && g_w3a.h == h; g_w3a.w = w; g_w3a.h = h;
    if (!was || same) return;
    if (!g_w3a.left) {
        uint8_t *b = w3_adapt_base(); if (!b || *(uint8_t *const *)(b + W3_ADAPT_GOT) != b + W3_ADAPT_OBJ || b[W3_ADAPT_OBJ + 0x29]) return;   // another build, or already on
        g_w3a.on = b + W3_ADAPT_OBJ + 0x29;
    }
    *g_w3a.on = 1; g_w3a.left = W3_ADAPT_FRAMES;
    LOG("[w3] output %dx%d: the eye adaptation starts afresh for %d frames", w, h, W3_ADAPT_FRAMES);
}
static void w3_adapt_present(void) { if (g_w3a.left && !--g_w3a.left) *g_w3a.on = 0; }
#endif
