package org.kivy.android;

import android.content.Intent;

/**
 * Callback for Android's Service.onTaskRemoved(), forwarded to Python by
 * org.kivy.android.PythonService.
 */
public interface TaskRemovedCallback {
    void onTaskRemoved(Intent rootIntent);
}
