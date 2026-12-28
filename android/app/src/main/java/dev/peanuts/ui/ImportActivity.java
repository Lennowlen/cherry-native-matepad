package dev.peanuts.ui;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * EVOLVED: 272 — Switch 1 import (igawa6/peanuts-native@4ae5c269's flow, on this app's own screen): the user picks their own prod.keys and title.keys (and, optional,
 * a firmware folder for the shared fonts), then a game as NSP, XCI, NSZ or XCZ; the importer (libnximport.so) probes it and writes a .nup into the Switch 1 library
 * (SwitchOne.packs), with its cover from the NACP (AutoCover). Keys and games stay on the phone: nothing is uploaded or downloaded. Running a Switch 1 game needs its
 * profile in this APK (docs/evolved/272-report.md, Switch 1).
 */
public final class ImportActivity extends Activity {
    private static final int PICK_PROD = 1, PICK_TITLE = 2, PICK_GAME = 3, PICK_FIRMWARE = 4;
    private static final Pattern TITLE_ID_IN_NAME = Pattern.compile("(?i)([0-9a-f]{16})");
    private TextView status;
    private LinearLayout list;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        int pad = Math.round(16 * getResources().getDisplayMetrics().density);
        LinearLayout box = new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setPadding(pad, pad, pad, pad);
        TextView title = new TextView(this); title.setText(dev.nxnative.android.Tx.s(dev.nxnative.android.R.string.ui_switch_1_import)); title.setTextSize(22); box.addView(title);
        TextView note = new TextView(this);
        note.setText(dev.nxnative.android.Tx.s(dev.nxnative.android.R.string.ui_your_own_prod_keys_and_title));
        box.addView(note);
        box.addView(button("Choose prod.keys", () -> pick(PICK_PROD, "*/*")));
        box.addView(button("Choose title.keys", () -> pick(PICK_TITLE, "*/*")));
        box.addView(button("Choose firmware folder (optional: shared fonts)", () -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), PICK_FIRMWARE)));
        box.addView(button("Import a game (.nsp, .xci, .nsz, .xcz)", () -> pick(PICK_GAME, "*/*")));
        box.addView(button("Stop", () -> { try { dev.peanuts.importer.Native.cancel(true); } catch (UnsatisfiedLinkError e) { say("the importer is not in this APK"); } }));
        status = new TextView(this); box.addView(status);
        list = new LinearLayout(this); list.setOrientation(LinearLayout.VERTICAL); box.addView(list);
        ScrollView sv = new ScrollView(this); sv.addView(box); setContentView(sv);
        say(keysState());
        refresh();
    }

    private Button button(String text, Runnable r) { Button b = new Button(this); b.setAllCaps(false); b.setText(text); b.setOnClickListener(v -> r.run()); return b; }
    private void pick(int code, String type) { Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(type); startActivityForResult(i, code); }
    private void say(String s) { runOnUiThread(() -> status.setText(s)); }

    private String keysState() {
        File p = new File(SwitchOne.keys(this), SwitchOne.PROD_KEYS), t = new File(SwitchOne.keys(this), SwitchOne.TITLE_KEYS);
        return (p.isFile() ? "prod.keys ready" : "prod.keys missing") + " · " + (t.isFile() ? "title.keys ready" : "title.keys missing (games with a ticket need it)");
    }

    private String nameOf(Uri u) {
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) return c.getString(0);
        } catch (RuntimeException e) { /* the provider has no name: the path's last part */ }
        String s = u.getLastPathSegment(); return s == null ? "file" : s;
    }

    private File copy(Uri u, File to) throws Exception {
        try (InputStream in = getContentResolver().openInputStream(u); OutputStream out = new FileOutputStream(to)) {
            if (in == null) throw new Exception("cannot open " + u);
            byte[] buf = new byte[1 << 20]; int n; while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        return to;
    }

    private File copy(File from, File to) throws Exception {
        try (InputStream in = new FileInputStream(from); OutputStream out = new FileOutputStream(to)) {
            byte[] buf = new byte[1 << 20]; int n; while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        return to;
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (result != RESULT_OK || data == null || data.getData() == null) return;
        Uri u = data.getData();
        new Thread(() -> {
            try {
                if (code == PICK_PROD || code == PICK_TITLE) {
                    File k = copy(u, new File(SwitchOne.keys(this), code == PICK_PROD ? SwitchOne.PROD_KEYS : SwitchOne.TITLE_KEYS));
                    int r = code == PICK_PROD ? dev.peanuts.importer.Native.keys(k.getPath()) : 0;
                    say(keysState() + (r < 0 ? " · prod.keys not read: " + dev.peanuts.importer.Native.lastError() : ""));
                } else if (code == PICK_FIRMWARE) {
                    say("firmware folder chosen: its shared fonts are read at the next import");
                    getContentResolver().takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                } else if (code == PICK_GAME) importGame(u);
            } catch (Throwable e) { say("import failed: " + e.getMessage()); }
        }, "switch1-import").start();
    }

    private void importGame(Uri u) throws Exception {
        String name = nameOf(u);
        if (!SwitchOne.container(name)) { say(name + ": not an NSP, XCI, NSZ or XCZ"); return; }
        File prod = new File(SwitchOne.keys(this), SwitchOne.PROD_KEYS);
        if (!prod.isFile()) { say("choose your prod.keys first"); return; }
        if (dev.peanuts.importer.Native.keys(prod.getPath()) < 0) { say("prod.keys not read: " + dev.peanuts.importer.Native.lastError()); return; }
        File tmpDir = new File(getCacheDir(), "switch1-import");
        if (!tmpDir.isDirectory() && !tmpDir.mkdirs()) throw new Exception("cannot create importer cache");
        List<File> temps = new ArrayList<>();
        File tmp = new File(tmpDir, "selected-" + name);
        say("copying " + name + " …"); copy(u, tmp); temps.add(tmp);
        try {
            String probe = dev.peanuts.importer.Native.probe(tmp.getPath());
            if (probe == null) { say(name + ": " + dev.peanuts.importer.Native.lastError()); return; }
            JSONArray titles = new JSONArray(probe); String base = null, label = name;
            for (int i = 0; i < titles.length(); i++) {
                JSONObject t = titles.getJSONObject(i);
                if ("application".equals(t.optString("kind")) || base == null) {
                    base = applicationId(t.optString("title_id"));
                    label = t.optString("name", name);
                }
            }
            if (base == null) { say(name + ": no title found"); return; }
            /* A game update is commonly a separate NSP beside the base XCI. The old
             * one-file path silently imported only the selected file, which made an
             * otherwise supported game look like an unsupported base version. Add
             * sibling containers for the same application before writing the NUP. */
            String selectedPath = Upstream.documentToPath(u);
            File parent = selectedPath == null ? null : new File(selectedPath).getParentFile();
            if (parent != null && parent.isDirectory()) {
                File[] siblings = parent.listFiles(f -> f.isFile() && SwitchOne.container(f.getName()) && !f.equals(new File(selectedPath)));
                if (siblings != null) {
                    Arrays.sort(siblings, Comparator.comparing(File::getName, String.CASE_INSENSITIVE_ORDER));
                    for (File sibling : siblings) {
                        Matcher m = TITLE_ID_IN_NAME.matcher(sibling.getName());
                        if (m.find() && !base.equalsIgnoreCase(applicationId(m.group(1)))) continue;
                        File extra = new File(tmpDir, "sibling-" + temps.size() + "-" + sibling.getName());
                        say("copying " + sibling.getName() + " …");
                        copy(sibling, extra); temps.add(extra);
                    }
                }
            }
            File out = new File(SwitchOne.packs(this), base + ".nup");
            File next = new File(SwitchOne.packs(this), base + ".nup.importing");
            dev.peanuts.importer.Native.cancel(false);
            String[] inputs = temps.stream().map(File::getPath).toArray(String[]::new);
            int r = dev.peanuts.importer.Native.writeNup(next.getPath(), inputs, base, -1, new String[0], (step, done, total) -> say(step + " " + (total > 0 ? done * 100 / total : 0) + " %"));
            if (r != 0) { say(label + ": " + dev.peanuts.importer.Native.lastError()); next.delete(); return; }
            if (out.isFile() && !out.delete()) { next.delete(); say(label + ": cannot replace the existing NUP"); return; }
            if (!next.renameTo(out)) { next.delete(); say(label + ": cannot finish the imported NUP"); return; }
            AutoCover.of(this, tmp, base);
            say(label + " (" + base + ") imported: " + out.getName());
            runOnUiThread(this::refresh);
        } finally { for (File f : temps) f.delete(); }
    }

    /** Switch 1 updates and add-ons use the same application ID with low title-ID bits set. */
    private static String applicationId(String titleId) {
        try { return String.format(Locale.ROOT, "%016X", Long.parseUnsignedLong(titleId, 16) & ~0xFFFL); }
        catch (RuntimeException e) { return titleId == null ? null : titleId; }
    }

    private void refresh() {
        list.removeAllViews();
        for (File f : SwitchOne.imported(this)) {
            LinearLayout row = new LinearLayout(this); row.setOrientation(LinearLayout.HORIZONTAL);
            String tid = f.getName().replace(".nup", "");
            File cover = AutoCover.file(this, tid);
            if (cover.isFile()) { ImageView iv = new ImageView(this); iv.setImageBitmap(BitmapFactory.decodeFile(cover.getPath())); int s = Math.round(64 * getResources().getDisplayMetrics().density); row.addView(iv, s, s); }
            TextView t = new TextView(this); t.setText("  " + tid + " · " + (f.length() >> 20) + " MiB"); row.addView(t);
            list.addView(row);
        }
    }
}
