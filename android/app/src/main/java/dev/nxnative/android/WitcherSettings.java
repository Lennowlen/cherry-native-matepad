package dev.nxnative.android;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;

import java.util.List;
import java.util.function.Consumer;

/**
 * The Witcher 3 Remastered's own picture settings: the output size, how far the 3D scene may fall, the sun's shadow maps and the game's own sharpening. The host writes them into copies of the
 * game's own graphics profiles at start (dm/host/w3_profile.h: DM_W3_OUTPUT, DM_W3_SCENE, DM_W3_SHADOWS, DM_W3_SHARPEN, DM_W3_TEXTURES). An output above the mode's own changes nothing.
 */
final class WitcherSettings {
    private WitcherSettings() {}

    static final String TITLE_ID = "040012F028BC2000";
    static final String[] OUTPUTS = {"", "900", "720", "576", "540", "480"}, SCENES = {"", "half", "min", "sharp", "60", "67", "75"}, SHADOWS = {"", "light"};   // the first is the game's own: no line
    /** The game sharpens after the upscaler, which sharpens too: off unless the player asks for it */
    static final String[] SHARPEN = {"", "own"};
    /** FSR 3.1 on this game's swaying plants: more of the history kept where one leaf uncovers another and in motion, or FSR's own values */
    static final String[] STEADY = {"", "own"};
    /** The game picks textures finer than the output for DLSS, which shimmers with FSR when the camera moves: the output's own detail unless the player asks for the game's */
    static final String[] TEXTURES = {"", "own"};
    private static final String K_TEXTURES = "w3_textures";
    private static final String K_OUTPUT = "w3_output", K_SCENE = "w3_scene", K_SHADOWS = "w3_shadows", K_SHARPEN = "w3_sharpen", K_STEADY = "w3_steady";

    static boolean on(String id) { return TITLE_ID.equalsIgnoreCase(id); }

    /** An output's size as the host writes it: 16:9, the width a multiple of eight */
    static String size(String output) { int h = Integer.parseInt(output); return (h * 16 / 9 + 4) / 8 * 8 + "x" + h; }

    /** The output's height in play: the mode's own (720 handheld, 1080 docked), or the player's lower one */
    private static int height(SharedPreferences sp, String id) {
        int own = GameDisplay.DOCK.equals(GameDisplay.s1Mode(sp, id)) ? 1080 : 720, o = at(sp, id, K_OUTPUT, OUTPUTS);
        return o > 0 ? Math.min(own, Integer.parseInt(OUTPUTS[o])) : own;
    }

    /** A fixed scene as "432p (0.6x)": the game's own steps, 56 from half of the output to all of it, down to 12 pixels (w3_profile.h's values give these steps) */
    static String scene(int output, int step, String scale) { int half = output / 2; return (half + (output - half) * step / 56) / 12 * 12 + "p (" + scale + "x)"; }

    private static int at(SharedPreferences sp, String id, String k, String[] choices) { return EldenSettings.index(choices, sp.getString(GameDisplay.gk(k, id), "")); }

    static void pictureRows(MainActivity a, String id, Consumer<Ui.Setting> add, Runnable done) {
        if (!on(id)) return;
        String[] outs = new String[OUTPUTS.length]; outs[0] = Tx.s(R.string.w3_output_own);
        for (int i = 1; i < outs.length; i++) outs[i] = size(OUTPUTS[i]);
        row(a, id, "🪟", R.string.er_output, K_OUTPUT, OUTPUTS, outs, add, done);
        int h = height(Prefs.of(a), id);
        row(a, id, "🏰", R.string.er_scene, K_SCENE, SCENES, new String[] {Tx.s(R.string.er_scene_dynamic), Tx.s(R.string.w3_scene_half, scene(h, 0, "0.5")), Tx.s(R.string.w3_scene_fixed, scene(h, 0, "0.5")),
            Tx.s(R.string.w3_scene_sharp), Tx.s(R.string.w3_scene_fixed, scene(h, 12, "0.6")), Tx.s(R.string.w3_scene_fixed, scene(h, 19, "0.67")), Tx.s(R.string.w3_scene_fixed, scene(h, 28, "0.75"))}, add, done);
        row(a, id, "🌒", R.string.w3_shadows, K_SHADOWS, SHADOWS, new String[] {Tx.s(R.string.w3_shadows_own), Tx.s(R.string.w3_shadows_light)}, add, done);
        row(a, id, "✨", R.string.w3_sharpen, K_SHARPEN, SHARPEN, new String[] {Tx.s(R.string.game_off), Tx.s(R.string.w3_shadows_own)}, add, done);
        row(a, id, "🧱", R.string.w3_textures, K_TEXTURES, TEXTURES, new String[] {Tx.s(R.string.w3_steady_more), Tx.s(R.string.w3_shadows_own)}, add, done);
        row(a, id, "🌿", R.string.w3_steady, K_STEADY, STEADY, new String[] {Tx.s(R.string.w3_steady_more), Tx.s(R.string.w3_steady_own)}, add, done);
    }

    private static void row(MainActivity a, String id, String icon, int title, String k, String[] values, String[] labels, Consumer<Ui.Setting> add, Runnable done) {
        int cur = at(Prefs.of(a), id, k, values);
        add.accept(new Ui.Setting(a, icon, Tx.s(title), v -> new AlertDialog.Builder(a).setTitle(Tx.s(title)).setSingleChoiceItems(labels, cur, (d, w) -> {
            SharedPreferences.Editor e = Prefs.of(a).edit();
            if (w == 0) e.remove(GameDisplay.gk(k, id)); else e.putString(GameDisplay.gk(k, id), values[w]);
            e.apply(); d.dismiss(); done.run();
        }).setNegativeButton(Tx.s(R.string.common_cancel), null).show()).value(labels[cur]).chevron(a).note(Tx.s(R.string.er_next_start)));
    }

    /** The start's lines; the game's own settings add none, but its sharpening is off by default */
    static void env(Context c, String id, List<String> env) {
        if (!on(id)) return;
        SharedPreferences sp = Prefs.of(c); int o = at(sp, id, K_OUTPUT, OUTPUTS), s = at(sp, id, K_SCENE, SCENES), l = at(sp, id, K_SHADOWS, SHADOWS);
        if (o > 0) env.add("DM_W3_OUTPUT=" + OUTPUTS[o]);
        if (s > 0) env.add("DM_W3_SCENE=" + SCENES[s]);
        if (l > 0) env.add("DM_W3_SHADOWS=" + SHADOWS[l]);
        if (at(sp, id, K_SHARPEN, SHARPEN) == 0) env.add("DM_W3_SHARPEN=off");
        if (at(sp, id, K_TEXTURES, TEXTURES) == 0) env.add("DM_W3_TEXTURES=steady");
        if (at(sp, id, K_STEADY, STEADY) == 0) { env.add("DM_VK_FSR3_DISOCC=0.25"); env.add("DM_VK_FSR3_VELOCITY=0"); }
    }
}
