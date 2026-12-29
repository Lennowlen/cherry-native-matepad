package dev.nxnative.android;

/** Defaults for the MatePad build. Existing manual choices are read by GameDisplay first. */
final class MatePadTuning {
    static final String MODE = "handheld", SCALE = "0.75", FILTER = "fxaa";
    static final String OPT = "matepad_replay";
    static final String[] SCALES = {"0.5", SCALE, "1", "1"};
    static final String[] FILTERS = {FILTER, FILTER, "sgsr1", FILTER};
    static final String[] SWITCHES = {
        "DM_VK_MALI_UPLOAD_OPT=1", "DM_VK_MALI_ARCH_OPT=1", "DM_VK_MALI_REPLAY_OPT=1",
        "DM_VK_MALI_WORKER_OPT=1"
    };
    static final String WORKER_SWITCH = "DM_VK_MALI_WORKER_OPT=1";

    static boolean enabled(String app, String model) {
        return "dev.nxnative.android.matepad".equals(app) && model != null
            && "LRT-W09".equalsIgnoreCase(model.replace('_', '-'));
    }

    static boolean switchOne(String id) {
        return id != null && id.length() == 16 && id.startsWith("01");
    }

    /** These switches reduce replay and synchronization overhead. They do not change resolution, filter, or draw features. */
    static boolean tuned(int preset) { return preset >= 0 && preset < SCALES.length; }

    static int selected(String mode, String scale, String filter, boolean opt) {
        if (MODE.equals(mode)) for (int i = 0; i < SCALES.length; i++) {
            if (SCALES[i].equals(scale) && FILTERS[i].equals(filter) && tuned(i) == opt) return i;
        }
        return -1;
    }

    static int fallbackCap(boolean device, boolean gameTiming, int original) {
        return device && !gameTiming && original == 60 ? 30 : original;
    }

    static void addSwitches(java.util.List<String> env, boolean opt, boolean hasProfile, boolean lowRam) {
        if (!opt || lowRam) return;
        if (env.stream().noneMatch(line -> line.startsWith("DM_VK_MALI_WORKER_OPT="))) env.add(WORKER_SWITCH);
        if (hasProfile) return;
        for (String value : SWITCHES) {
            String prefix = value.substring(0, value.indexOf('=') + 1);
            if (env.stream().noneMatch(line -> line.startsWith(prefix))) env.add(value);
        }
    }
}
