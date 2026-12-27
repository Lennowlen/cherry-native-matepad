// EVOLVED: The Witcher 3's output, scene and shadow choices in its own graphics profiles (w3_profile.h)
#include <assert.h>
#include "../w3_profile.h"
static const char *const P = "// a note\r\n[Viewport]\r\nResolution=\"1280x720\"\r\nTargetFrameRate=40\r\n\r\n[Rendering]\r\nCascadeShadowmapSize=1024\r\nGrassDensity=1650\r\n\r\n[Rendering/DRS]\r\nMinResolutionRangePercent=0.12\r\n\r\n[Rendering/TAA]\r\nCASAmount=0.4";
static const char *TX;   // the textures choice
static const char *SH;   // the sharpening choice of the next runs
static char *run(const char *p, const char *o, const char *s, const char *l) {
    w3_choice c; char what[160], why[160]; assert(w3_choice_parse(&c, o, s, l, SH, TX)); return w3_edit(p, strlen(p), &c, what, sizeof what, why, sizeof why);
}
int main(int ac, char **av) {
    if (ac > 1) {   // a real profile: t_w3_profile <file> <output> <scene> <shadows>
        static char b[65536]; FILE *f = fopen(av[1], "rb"); assert(f); b[fread(b, 1, sizeof b - 1, f)] = 0; fclose(f);
        char *t = run(b, av[2], av[3], (SH = ac > 5 ? av[5] : NULL, av[4])); assert(t); fputs(t, stdout); free(t); return 0;
    }
    w3_choice c; assert(!w3_choice_parse(&c, "541", 0, 0, 0, 0) && !w3_choice_parse(&c, "5x", 0, 0, 0, 0) && !w3_choice_parse(&c, 0, "x", 0, 0, 0) && !w3_choice_parse(&c, 0, 0, "x", 0, 0) && !w3_choice_parse(&c, 0, 0, 0, "x", 0));
    char *t = run(P, "", "", ""); assert(!strcmp(t, P)); free(t);
    t = run(P, "900", NULL, NULL); assert(!strcmp(t, P)); free(t);   // never raised
    t = run(P, "540", NULL, NULL); assert(strstr(t, "Resolution=\"960x540\"\r\nTargetFrameRate=40\r\n") && !strstr(t, "1280x720") && strlen(t) == strlen(P) - 1); free(t);
    t = run(P, "576", "min", "light");
    assert(strstr(t, "Resolution=\"1024x576\"\r\n") && strstr(t, "[Rendering/DRS]\r\nForceMinRes=true\r\nMinResolutionRangePercent=0.0\r\n\r\n") && strstr(t, "CascadeShadowmapSize=512\r\n") && strstr(t, "GrassDensity=1650\r\n") && strstr(t, "// a note\r\n")); free(t);
    t = run("[Viewport]\nResolution=\"1920x1080\"", "720", "half", "light");   // no section, no end of line
    assert(!strcmp(t, "[Viewport]\nResolution=\"1280x720\"\n[Rendering/DRS]\nMinResolutionRangePercent=0.0\n")); free(t);
    assert(!run("[Rendering]\nResolution=\"1920x1080\"\n", "720", 0, 0) && !run("", "720", 0, 0));
    SH = "off"; t = run(P, 0, 0, 0); assert(strstr(t, "[Rendering/TAA]\r\nCASAmount=0.0") && !strstr(t, "0.4") && strlen(t) == strlen(P)); free(t);
    SH = NULL; t = run(P, 0, "sharp", 0); assert(strstr(t, "TargetFrameRate=30\r\n") && strstr(t, "Percent=0.12") && strlen(t) == strlen(P)); free(t);
    t = run(P, 0, "60", 0); assert(strstr(t, "[Rendering/DRS]\r\nDynamicResolutionPercentage=0.22\r\nMinResolutionRangePercent=0.12\r\n") && !strstr(t, "ForceMinRes") && strstr(t, "TargetFrameRate=40\r\n")); free(t);
    t = run(P, 0, "75", 0); assert(strstr(t, "DynamicResolutionPercentage=0.505\r\n")); free(t);
    assert(!w3_choice_parse(&c, 0, "61", 0, 0, 0));
    assert(!w3_choice_parse(&c, 0, 0, 0, 0, "x")); TX = "steady"; t = run(P, 0, 0, 0);
    assert(strstr(t, "[Rendering]\r\nMaxTextureAnizotropy=8\r\nTextureMipBias=1.0\r\nCascadeShadowmapSize=1024\r\n") && strstr(t, "CASAmount=0.4")); free(t);
    puts("t_w3_profile: ok"); return 0;
}
