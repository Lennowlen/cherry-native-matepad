package dev.nxnative.android;
import java.util.*;

public final class MatePadTuningTest {
    static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        String app = "dev.nxnative.android.matepad";
        check(MatePadTuning.enabled(app, "LRT-W09") && MatePadTuning.enabled(app, "LRT_W09"));
        check(!MatePadTuning.enabled(app, null) && !MatePadTuning.enabled(app, "Other"));
        check(!MatePadTuning.enabled("dev.nxnative.android", "LRT-W09"));
        check(MatePadTuning.switchOne("0100000000000000"));
        check(!MatePadTuning.switchOne("0400000000000000") && !MatePadTuning.switchOne(null));
        for (int i = 0; i < 4; i++) check(i == MatePadTuning.selected("handheld", MatePadTuning.SCALES[i],
                MatePadTuning.FILTERS[i], MatePadTuning.tuned(i)));
        for (int i = 0; i < 4; i++) check(MatePadTuning.tuned(i));
        check(MatePadTuning.selected("dock", "0.5", "fxaa", true) == -1);
        check(MatePadTuning.fallbackCap(true, false, 60) == 30);
        check(MatePadTuning.fallbackCap(true, true, 60) == 60);
        check(MatePadTuning.fallbackCap(false, false, 60) == 60);
        check(MatePadTuning.fallbackCap(true, false, -1) == -1);
        List<String> lines = new ArrayList<>();
        MatePadTuning.addSwitches(lines, false, false, false);
        MatePadTuning.addSwitches(lines, true, true, false);
        MatePadTuning.addSwitches(lines, true, false, true);
        check(lines.size() == 1 && lines.contains(MatePadTuning.WORKER_SWITCH));
        lines.clear();
        lines.add("DM_VK_MALI_UPLOAD_OPT=0");
        MatePadTuning.addSwitches(lines, true, false, false);
        MatePadTuning.addSwitches(lines, true, false, false);
        check(lines.size() == 4 && !lines.contains("DM_VK_MALI_UPLOAD_OPT=1"));
        check(lines.stream().noneMatch(x -> x.startsWith("DM_SAVE") || x.contains("FPS")));
        System.out.println("MatePad profile checks passed");
    }
}
