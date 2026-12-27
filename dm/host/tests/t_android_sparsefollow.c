// A sparse texture the GPU writes keeps the GPU's texels when the game maps more of it (dm/gfx/vk_android/vka_sparse_follow.h; vka_tex.c upload_sparse_parts). The model has an
// image of 4 levels, each one band of 8 tiles, and a storage that stays zero because the game streams every tile in with a GPU copy, as Mario Kart World does with its atlases
#include "../../gfx/vk_android/vka_sparse_follow.h"
#include <stdio.h>
#include <string.h>

static int g_fail;
#define CHECK(c, ...) do { if (!(c)) { g_fail++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

enum { NL = 4, NT = 8, TEXEL = 7, CPU = 3 };
typedef struct { int img[NL][NT], sto[NL][NT], changed[NL]; } tex;

static void refresh(tex *t, int base, int all, int owned, uint32_t keep, int follow) {
    for (int l = base; l < NL; l++) {
        int m = vksf_level(0, all, owned, keep, (uint32_t)l, follow);
        if (m == VKSF_UPLOAD_ALL || (m == VKSF_UPLOAD_CHANGED && t->changed[l])) memcpy(t->img[l], t->sto[l], sizeof t->img[l]);   // a band is taken whole
        t->changed[l] = 0;
    }
}
static int count(const tex *t, int l, int v) { int n = 0; for (int i = 0; i < NT; i++) n += t->img[l][i] == v; return n; }

int main(void) {
    for (int follow = 1; follow <= 2; follow++) {   // 1: the rule; 2: as in 350 to 353, which loses the tiles
        tex t = {0};
        refresh(&t, 3, 1, 0, 0, follow);   // frame 191: the image starts at its coarsest level
        for (int i = 0; i < NT; i++) t.img[3][i] = TEXEL;
        t.changed[0] = t.changed[1] = t.changed[2] = 1;   // frame 298: finer levels mapped, the image made again with level 3 copied over
        refresh(&t, 0, 1, 1, 3, follow);
        CHECK(count(&t, 3, TEXEL) == NT, "follow %d: the level both images hold lost its texels in the rebase", follow);
        for (int i = 0; i < 4; i++) t.img[0][i] = TEXEL;   // four tiles streamed in by GPU copies
        t.changed[0] = 1;   // frame 310: a fifth tile mapped in the same band
        refresh(&t, 0, 0, 1, 0, follow);
        t.img[0][4] = TEXEL;
        CHECK(count(&t, 0, TEXEL) == (follow == 1 ? 5 : 1), "follow %d: %d tiles of 5 left after a mapping beside them", follow, count(&t, 0, TEXEL));
    }
    // a level the image did not hold before is read from its storage, the GPU's or not: the game may have filled it before mapping it
    CHECK(vksf_level(0, 1, 1, 3, 0, 1) == VKSF_UPLOAD_ALL && vksf_level(0, 1, 1, 0, 2, 1) == VKSF_UPLOAD_ALL, "a new finer level not uploaded");
    // a kept level's tiles are bound in the new residency image, and those mapped later too
    CHECK(vksf_level(0, 1, 1, 3, 3, 1) == VKSF_BIND_ALL && vksf_level(0, 0, 1, 0, 3, 1) == VKSF_BIND_CHANGED, "tiles of a GPU-written level not bound");
    // a texture only the CPU writes follows its storage as before
    tex t = {0}; t.sto[1][2] = CPU; t.changed[1] = 1; refresh(&t, 0, 0, 0, 0, 1);
    CHECK(t.img[1][2] == CPU, "a CPU write not taken");
    for (int all = 0; all < 2; all++) CHECK(vksf_level(1, all, 1, 0, 0, 1) == (all ? VKSF_BIND_ALL : VKSF_BIND_CHANGED), "bind only");
    printf(g_fail ? "%d FAILED\n" : "t_android_sparsefollow: ok\n", g_fail);
    return g_fail != 0;
}
