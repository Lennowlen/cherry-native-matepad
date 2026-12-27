package dev.nxnative.android;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The launcher's slow reads off the main thread, on a named thread (from Banana's Background: only the queue used here). */
final class Background {
    private Background() {}

    /** The looks at the connected gamepads (MainActivity's Player 1 row and picker): one at a time */
    static final ExecutorService LOOK = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "nx-launcher-look");
        t.setDaemon(true);
        return t;
    });
}
