// The Witcher 3's eye adaptation after a size change (w3_adapt.h): on for 30 frames, only in the build it was found in
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
typedef struct { char name[16]; uint8_t *base; char build_id[33]; int nro; } module_t;
static module_t g_mod[1]; static int g_nmod = 1;
#define LOG(...) ((void)0)
#include "../../gfx/nvn/w3_adapt.h"
int main(void) {
    uint8_t *b = calloc(1, W3_ADAPT_OBJ + 64), *on = b + W3_ADAPT_OBJ + 0x29; assert(b);
    strcpy(g_mod[0].name, "main"); strcpy(g_mod[0].build_id, W3_ADAPT_BUILD); g_mod[0].base = b; *(uint8_t **)(b + W3_ADAPT_GOT) = b + W3_ADAPT_OBJ;
    w3_adapt_window(1280, 720); assert(!*on); w3_adapt_window(1280, 720); assert(!*on);   // the first window and the same size: nothing
    w3_adapt_window(1536, 864); assert(*on); for (int i = 0; i < 10; i++) w3_adapt_present();
    w3_adapt_window(1280, 720); for (int i = 0; i < 29; i++) { w3_adapt_present(); assert(*on); }   // changed again meanwhile: 30 frames from there
    w3_adapt_present(); assert(!*on); w3_adapt_present(); assert(!*on);
    *on = 1; w3_adapt_window(1536, 864); for (int i = 0; i < 40; i++) w3_adapt_present(); assert(*on); *on = 0;   // the game's own choice stays
    g_mod[0].build_id[0] = '0'; w3_adapt_window(1280, 720); assert(!*on);   // another build
    puts("t_w3_adapt: ok"); free(b); return 0;
}
