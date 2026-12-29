package dev.nxnative.android;

import android.content.Context;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.Arrays;
import java.util.Comparator;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Chooses a launch-time MatePad preset from the newest run log. The renderer
 * reads DM_RES_SCALE while it starts, so this deliberately applies on the next
 * launch and never changes a running frame.
 */
final class MatePadAdaptive {
    static final String KEY = "matepad_adaptive";
    static final int INDEX = MatePadTuning.SCALES.length;
    private static final Pattern FPS = Pattern.compile("(?:;|\\s)([0-9]+(?:\\.[0-9]+)?) fps");
    private static final Pattern FPS_SUMMARY = Pattern.compile("\\[vk\\] fps:\\s*([0-9]+(?:\\.[0-9]+)?)");
    private static final Pattern GPU = Pattern.compile("GPU busy p50/p90\\s+([0-9]+(?:\\.[0-9]+)?)/");

    static final class Choice {
        final String factor, upscaler;
        Choice(String factor, String upscaler) { this.factor = factor; this.upscaler = upscaler; }
    }

    /** Hysteresis keeps a slow title from bouncing between two scales at every launch. */
    static Choice choose(double fps, double gpuP50, String currentFactor, String currentUpscaler) {
        if (Double.isNaN(fps) && Double.isNaN(gpuP50)) return new Choice(currentFactor, currentUpscaler);
        String current = "0.5".equals(currentFactor) || "0.75".equals(currentFactor) || "1".equals(currentFactor)
                ? currentFactor : "1";
        double f = Double.isNaN(fps) ? 30.0 : fps;
        double g = Double.isNaN(gpuP50) ? 0.0 : gpuP50;
        String next = current;
        if ("1".equals(current)) {
            if (f < 22.0 || g >= 45.0) next = "0.5";
            else if (f < 29.0 || g >= 31.0) next = "0.75";
        } else if ("0.75".equals(current)) {
            if (f < 26.0 || g >= 39.0) next = "0.5";
            else if (f >= 30.0 && g < 25.0) next = "1";
        } else if (f >= 30.0 && g < 27.0) {
            next = "0.75";
        }
        return new Choice("1".equals(next) ? "1" : next, "1".equals(next) ? "sgsr1" : "fxaa");
    }

    /** Reads only the tail of the newest title log, keeping launch overhead bounded. */
    static Choice fromLatestLog(Context context, String id, String currentFactor, String currentUpscaler) {
        if (context == null || id == null) return new Choice(currentFactor, currentUpscaler);
        File ext = context.getExternalFilesDir(null);
        if (ext == null) return new Choice(currentFactor, currentUpscaler);
        File dir = new File(ext, "logs");
        File[] logs = dir.listFiles((d, name) -> name.startsWith(id + "-") && name.endsWith(".log"));
        if (logs == null || logs.length == 0) return new Choice(currentFactor, currentUpscaler);
        Arrays.sort(logs, Comparator.comparingLong(File::lastModified).reversed());
        double fps = Double.NaN, gpu = Double.NaN;
        try (RandomAccessFile in = new RandomAccessFile(logs[0], "r")) {
            long start = Math.max(0, in.length() - (256L << 10));
            in.seek(start);
            String line;
            while ((line = in.readLine()) != null) {
                if (!line.contains("pace up to frame") && !line.contains("[vk] fps:")) continue;
                Matcher fm = FPS.matcher(line);
                if (fm.find()) fps = Double.parseDouble(fm.group(1));
                else {
                    fm = FPS_SUMMARY.matcher(line);
                    if (fm.find()) fps = Double.parseDouble(fm.group(1));
                }
                Matcher gm = GPU.matcher(line);
                if (gm.find()) gpu = Double.parseDouble(gm.group(1));
            }
        } catch (IOException | NumberFormatException ignored) {
            return new Choice(currentFactor, currentUpscaler);
        }
        return choose(fps, gpu, currentFactor, currentUpscaler);
    }
}
