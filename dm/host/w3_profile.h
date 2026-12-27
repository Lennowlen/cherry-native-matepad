// The Witcher 3 Remastered (040012F028BC2000): the player's output size, 3D scene and shadow choices, written into copies of the game's own four graphics profiles
// (bin/config/platform/switch2/profiles/*.ini), which the game then reads through DM_ROMFS_OVERLAY. The executable is not touched. Pure text editing, so that
// dm/host/tests/t_w3_profile.c runs it on any machine; hle_fs.c dm_w3_start reads and writes the files.
//   DM_W3_OUTPUT=<height>   the output is at most this high, 16:9 (a profile that is already lower is kept)
//   DM_W3_SCENE=half|min    half: the dynamic scene may fall to half of the output; min: it is always half of the output
//   DM_W3_SCENE=sharp       the performance profiles aim for 30 fps as the quality ones do, not 40: more GPU time a frame, a larger scene
//   DM_W3_SCENE=60|67|75   the scene is always this percent of the output (the game's DynamicResolutionPercentage: 0 is half of the output, 1 all of it; not negative, its
//                           dynamic resolution takes it as it is and measures no load), so where the GPU cannot keep up the frame rate falls, not the size
//   DM_W3_SHADOWS=light     half the size of the sun's shadow maps
//   DM_W3_SHARPEN=off       no sharpening of the game's own (CASAmount): the upscaler sharpens already, and twice brings out every stair step
//   DM_W3_TEXTURES=steady   TextureMipBias=1 and 8x anisotropy. The game takes textures log2(scene / output) - 1 levels finer (main+0x437d90: -1.6 at 67%, -1.7 at 60%), which is what
//                           DLSS wants: FSR adds that detail up in a still picture, but it shimmers as soon as the camera moves, and costs GPU time. With 1 the detail is the output's own
#ifndef W3_PROFILE_H
#define W3_PROFILE_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *const w3_profiles[4] = {"handheld_performance", "handheld_quality", "console_performance", "console_quality"};
typedef struct { int output, scene, light, soft, steady; } w3_choice;   // output 0: the game's own; scene 0 the game's, 1 half, 2 min, 3 sharp, else the fixed percent

// 0 when a value is not one of the choices (nothing is changed then)
static int w3_choice_parse(w3_choice *c, const char *out, const char *scene, const char *shadows, const char *sharpen, const char *textures) {
    memset(c, 0, sizeof *c);
    if (out && *out) { char *e; long v = strtol(out, &e, 10); if (*e || v < 360 || v > 1080 || v % 4) return 0; c->output = (int)v; }
    if (scene && *scene) { if (!strcmp(scene, "half")) c->scene = 1; else if (!strcmp(scene, "min")) c->scene = 2; else if (!strcmp(scene, "sharp")) c->scene = 3; else if (!strcmp(scene, "60") || !strcmp(scene, "67") || !strcmp(scene, "75")) c->scene = atoi(scene); else return 0; }
    if (shadows && *shadows) { if (strcmp(shadows, "light")) return 0; c->light = 1; }
    if (sharpen && *sharpen) { if (strcmp(sharpen, "off")) return 0; c->soft = 1; }
    if (textures && *textures) { if (strcmp(textures, "steady")) return 0; c->steady = 1; }
    return 1;
}

// The [section] body in t: 1 with its first byte and its end
static int w3_section(const char *t, const char *sec, size_t *from, size_t *to) {
    size_t sl = strlen(sec);
    for (const char *p = t; *p;) {
        const char *nl = strchr(p, '\n'), *e = nl ? nl + 1 : p + strlen(p);
        if (*p == '[' && !strncmp(p + 1, sec, sl) && p[1 + sl] == ']') {
            *from = (size_t)(e - t);
            for (p = e; *p && *p != '[';) { nl = strchr(p, '\n'); p = nl ? nl + 1 : p + strlen(p); }
            *to = (size_t)(p - t); return 1;
        }
        p = e;
    }
    return 0;
}
// key's value in a section, quotes left out; 0 when there is none
static int w3_get(const char *t, const char *sec, const char *key, char *v, size_t vn, size_t *at, size_t *end) {
    size_t a, b, kl = strlen(key); if (!w3_section(t, sec, &a, &b)) return 0;
    for (size_t i = a; i < b;) {
        size_t e = i; while (e < b && t[e] != '\n' && t[e] != '\r') e++;
        if (!strncmp(t + i, key, kl) && t[i + kl] == '=') {
            size_t s = i + kl + 1, z = e; if (at) { *at = i; *end = e; }
            if (z > s + 1 && t[s] == '"' && t[z - 1] == '"') s++, z--;
            snprintf(v, vn, "%.*s", (int)(z - s), t + s); return 1;
        }
        while (e < b && (t[e] == '\n' || t[e] == '\r')) e++;
        i = e;
    }
    return 0;
}
// "line" (key=value) put in a section: over the key's line, else at the section's start, else in a new section at the end. Takes t, gives the new text (malloc'd) or NULL
static char *w3_set(char *t, const char *sec, const char *key, const char *val) {
    if (!t) return NULL;
    size_t n = strlen(t), a = n, b = n, from, to; char old[64], line[256]; const char *eol = strstr(t, "\r\n") ? "\r\n" : "\n";
    if (w3_get(t, sec, key, old, sizeof old, &a, &b)) snprintf(line, sizeof line, "%s=%s", key, val);
    else if (w3_section(t, sec, &from, &to)) { a = b = from; snprintf(line, sizeof line, "%s%s=%s%s", from && t[from - 1] != '\n' ? eol : "", key, val, eol); }
    else snprintf(line, sizeof line, "%s[%s]%s%s=%s%s", n && t[n - 1] != '\n' ? eol : "", sec, eol, key, val, eol);
    size_t l = strlen(line); char *o = malloc(n - (b - a) + l + 1);
    if (o) { memcpy(o, t, a); memcpy(o + a, line, l); memcpy(o + a + l, t + b, n - b + 1); }
    free(t); return o;
}
// One profile (n bytes) with the choices; NULL with why when it is not the file this knows. what: the profile's values for the log
static char *w3_edit(const char *src, size_t n, const w3_choice *c, char *what, size_t wn, char *why, size_t yn) {
    char v[64]; int w = 0, h = 0, sh = 0; char *t = malloc(n + 1);
    if (!t) { snprintf(why, yn, "out of memory"); return NULL; }
    memcpy(t, src, n); t[n] = 0;
    if (strlen(t) != n || !w3_get(t, "Viewport", "Resolution", v, sizeof v, NULL, NULL) || sscanf(v, "%dx%d", &w, &h) != 2 || w < 640 || h < 360) {
        snprintf(why, yn, "no [Viewport] Resolution in it"); free(t); return NULL;
    }
    if (c->output && c->output < h) { h = c->output; w = (h * 16 / 9 + 4) / 8 * 8; snprintf(v, sizeof v, "\"%dx%d\"", w, h); t = w3_set(t, "Viewport", "Resolution", v); }
    if (c->scene == 3 && w3_get(t, "Viewport", "TargetFrameRate", v, sizeof v, NULL, NULL) && atoi(v) > 30) t = w3_set(t, "Viewport", "TargetFrameRate", "30");
    if (c->scene == 1 || c->scene == 2) t = w3_set(t, "Rendering/DRS", "MinResolutionRangePercent", "0.0");
    if (c->scene == 2) t = w3_set(t, "Rendering/DRS", "ForceMinRes", "true");
    // 57 steps from half to all of the output, rounded down, then down to 12 pixels: a little above the exact value, for 768x432, 852x480 and 960x540 of 1280x720
    if (c->scene > 3) t = w3_set(t, "Rendering/DRS", "DynamicResolutionPercentage", c->scene == 60 ? "0.22" : c->scene == 67 ? "0.345" : "0.505");
    if (t && c->light && w3_get(t, "Rendering", "CascadeShadowmapSize", v, sizeof v, NULL, NULL) && (sh = atoi(v)) >= 1024) {
        sh /= 2; snprintf(v, sizeof v, "%d", sh); t = w3_set(t, "Rendering", "CascadeShadowmapSize", v);
    }
    if (c->soft) t = w3_set(t, "Rendering/TAA", "CASAmount", "0.0");
    if (c->steady) { t = w3_set(t, "Rendering", "TextureMipBias", "1.0"); t = w3_set(t, "Rendering", "MaxTextureAnizotropy", "8"); }
    if (!t) { snprintf(why, yn, "out of memory"); return NULL; }
    snprintf(what, wn, "output %dx%d, scene %s, shadows %s, sharpening %s, textures %s", w, h, c->scene == 60 ? "fixed at 60%" : c->scene == 67 ? "fixed at 67%" : c->scene == 75 ? "fixed at 75%" : c->scene == 3 ? "sized for 30 fps" : c->scene == 2 ? "always half" : c->scene ? "dynamic down to half" : "the game's", sh ? "halved" : "the game's", c->soft ? "off" : "the game's", c->steady ? "steady" : "the game's");
    return t;
}
#endif
