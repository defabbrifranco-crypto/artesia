package app.artesia.diario.b;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Android avvisa qui quando dal foglio di condivisione si sceglie davvero un'app. */
public class ShareReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        MainActivity.shared();
    }
}
