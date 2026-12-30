package app.artesia.diario;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.util.Base64;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.view.WindowManager;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.lang.ref.WeakReference;

/**
 * Il guscio Android: una sola schermata che mostra l'app contenuta nell'APK (mobile/) e le
 * presta quello che una pagina web non può fare da sé: fotocamera, scelta dei file,
 * condivisione, salvataggio e tasto «indietro». Il patto con la pagina è in mobile/src/android.ts.
 */
public class MainActivity extends Activity {
    static final String HOST = "appassets.androidplatform.net";
    static final String HOME = "https://" + HOST + "/assets/www/index.html";
    static final int PICK = 1;
    static final int CAMERA = 2;
    static final int SAVE = 3;
    private static final String TAG = "ARTESIA";
    private static final long DAY = 24L * 60 * 60 * 1000;

    private static WeakReference<MainActivity> current = new WeakReference<MainActivity>(null);

    private WebView web;
    private ValueCallback<Uri[]> chooser;
    /** la foto che la fotocamera sta scrivendo */
    private File shot;
    /** una foto arrivata quando la pagina non la aspettava più (app chiusa da Android) */
    private volatile File recovered;
    /** l'archivio per il PC, in preparazione o da consegnare */
    private File archive;
    private OutputStream out;
    private boolean failed;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        current = new WeakReference<MainActivity>(this);
        if (state != null) {
            shot = file(state.getString("shot"));
            archive = file(state.getString("archive"));
        }

        web = new WebView(this);
        web.setBackgroundColor(getResources().getColor(R.color.gesso));
        setContentView(web);

        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setGeolocationEnabled(false);
        // Wikimedia chiede ai programmi di presentarsi; il modello del telefono non serve dirlo
        settings.setUserAgentString("Mozilla/5.0 (Linux; Android) ARTESIA/" + version()
                + " (+https://github.com/defabbrifranco-crypto/artesia)");

        web.addJavascriptInterface(new Bridge(), "ArtesiaAndroid");
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Chooser());
        web.loadUrl(HOME);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (shot != null) state.putString("shot", shot.getAbsolutePath());
        if (archive != null) state.putString("archive", archive.getAbsolutePath());
    }

    @Override
    protected void onDestroy() {
        closeArchive();
        web.destroy();
        super.onDestroy();
    }

    /** «Indietro» chiude prima le finestre dell'app, poi torna alle pagine precedenti. */
    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript("window.artesiaBack ? window.artesiaBack() : false", new ValueCallback<String>() {
            @Override
            public void onReceiveValue(String handled) {
                if ("true".equals(handled)) return;
                if (web.canGoBack()) web.goBack();
                else moveTaskToBack(true);
            }
        });
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request == PICK) {
            Uri[] chosen = result == RESULT_OK ? picked(data) : null;
            if (chosen == null) answer(null);
            else copyThenAnswer(chosen);
        } else if (request == CAMERA) {
            File photo = shot;
            shot = null;
            boolean taken = result == RESULT_OK && photo != null && photo.length() > 0;
            if (taken) keepInGallery(photo);
            if (chooser != null) {
                answer(taken ? new Uri[] { Files.uri(photo) } : null);
            } else if (taken) {
                recovered = photo;
                js("window.artesiaRecovered && window.artesiaRecovered()");
            }
        } else if (request == SAVE) {
            Uri target = result == RESULT_OK && data != null ? data.getData() : null;
            if (target == null) done(false, "");
            else save(archive, target);
        }
    }

    /** Chiamato quando dal foglio di condivisione viene scelta un'app. */
    static void shared() {
        final MainActivity activity = current.get();
        if (activity != null) {
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    activity.js("window.artesiaShared && window.artesiaShared()");
                }
            });
        }
    }

    private void js(String script) {
        web.evaluateJavascript(script, null);
    }

    private void done(boolean ok, String message) {
        js("window.artesiaFileDone && window.artesiaFileDone(" + ok + ", " + JSONObject.quote(message) + ")");
    }

    private void answer(Uri[] uris) {
        if (chooser != null) {
            chooser.onReceiveValue(uris);
            chooser = null;
        }
    }

    private static Uri[] picked(Intent data) {
        if (data == null) return null;
        ClipData clip = data.getClipData();
        if (clip != null && clip.getItemCount() > 0) {
            Uri[] uris = new Uri[clip.getItemCount()];
            for (int i = 0; i < uris.length; i++) uris[i] = clip.getItemAt(i).getUri();
            return uris;
        }
        return data.getData() == null ? null : new Uri[] { data.getData() };
    }

    /**
     * I file scelti vengono prima copiati nell'app: Drive o Dropbox a volte li consegnano come
     * flusso che la pagina non sa rileggere a pezzi. Le foto HEIC diventano JPEG.
     */
    private void copyThenAnswer(final Uri[] chosen) {
        final ValueCallback<Uri[]> waiting = chooser;
        if (waiting == null) return;
        new Thread(new Runnable() {
            @Override
            public void run() {
                File folder = new File(getCacheDir(), Files.PICKED);
                folder.mkdirs();
                removeOld(folder, DAY);
                final Uri[] ready = new Uri[chosen.length];
                long stamp = System.currentTimeMillis();
                for (int i = 0; i < chosen.length; i++) {
                    try {
                        ready[i] = Files.uri(importCopy(chosen[i], folder, stamp + "-" + i + "_"));
                    } catch (Exception error) {
                        Log.w(TAG, "File non copiato", error);
                        ready[i] = chosen[i];
                    }
                }
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        // se intanto è stata aperta un'altra scelta, questa non interessa più
                        if (chooser == waiting) answer(ready);
                    }
                });
            }
        }).start();
    }

    private File importCopy(Uri source, File folder, String prefix) throws IOException {
        String type = String.valueOf(getContentResolver().getType(source));
        String name = displayName(source);
        if (type.equals("image/heic") || type.equals("image/heif")) {
            File jpeg = new File(folder, prefix + Files.clean(name) + ".jpg");
            if (toJpeg(source, jpeg)) return jpeg;
        }
        File copy = new File(folder, prefix + Files.clean(name));
        InputStream in = getContentResolver().openInputStream(source);
        if (in == null) throw new IOException("file non disponibile");
        transfer(in, new FileOutputStream(copy));
        return copy;
    }

    /** La pagina non sa aprire il formato HEIC di alcuni telefoni; Android (dalla 9) sì. */
    private boolean toJpeg(Uri source, File target) {
        try {
            InputStream in = getContentResolver().openInputStream(source);
            Bitmap picture;
            try {
                picture = BitmapFactory.decodeStream(in);
            } finally {
                if (in != null) in.close();
            }
            if (picture == null) return false;
            OutputStream to = new FileOutputStream(target);
            try {
                return picture.compress(Bitmap.CompressFormat.JPEG, 92, to);
            } finally {
                to.close();
                picture.recycle();
            }
        } catch (Exception error) {
            Log.w(TAG, "Foto HEIC non convertita", error);
            return false;
        } catch (OutOfMemoryError error) {
            Log.w(TAG, "Foto HEIC troppo grande", error);
            return false;
        }
    }

    private String displayName(Uri source) {
        try {
            Cursor cursor = getContentResolver().query(source,
                    new String[] { OpenableColumns.DISPLAY_NAME }, null, null, null);
            if (cursor != null) {
                try {
                    if (cursor.moveToFirst() && cursor.getString(0) != null) return cursor.getString(0);
                } finally {
                    cursor.close();
                }
            }
        } catch (Exception error) {
            Log.w(TAG, "Nome del file non disponibile", error);
        }
        return source.getLastPathSegment();
    }

    private static void transfer(InputStream in, OutputStream to) throws IOException {
        try {
            try {
                byte[] buffer = new byte[64 * 1024];
                for (int n = in.read(buffer); n >= 0; n = in.read(buffer)) to.write(buffer, 0, n);
            } finally {
                to.close();
            }
        } finally {
            in.close();
        }
    }

    private void openCamera() {
        File folder = new File(getCacheDir(), Files.PHOTOS);
        folder.mkdirs();
        removeOld(folder, DAY);
        shot = new File(folder, "scatto-" + System.currentTimeMillis() + ".jpg");
        Uri uri = Files.uri(shot);
        Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        intent.putExtra(MediaStore.EXTRA_OUTPUT, uri);
        intent.setClipData(ClipData.newRawUri("foto", uri));
        intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivityForResult(intent, CAMERA);
    }

    private void openPicker(boolean images, boolean several) {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(images ? "image/*" : "*/*");
        if (several) intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        startActivityForResult(intent, PICK);
    }

    /** Una copia di ogni foto scattata resta anche nella galleria del telefono (da Android 10). */
    private void keepInGallery(final File photo) {
        if (Build.VERSION.SDK_INT < 29) return;
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.MediaColumns.DISPLAY_NAME, "artesia-" + photo.getName().substring("scatto-".length()));
                    values.put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg");
                    values.put("relative_path", "Pictures/ARTESIA");
                    Uri target = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
                    if (target != null) copy(photo, target);
                } catch (Exception error) {
                    Log.w(TAG, "Foto non copiata in galleria", error);
                }
            }
        }).start();
    }

    private void copy(File source, Uri target) throws IOException {
        OutputStream to = getContentResolver().openOutputStream(target);
        if (to == null) throw new IOException("destinazione non disponibile");
        transfer(new FileInputStream(source), to);
    }

    private void save(final File source, final Uri target) {
        new Thread(new Runnable() {
            @Override
            public void run() {
                boolean written = false;
                try {
                    if (source != null) {
                        copy(source, target);
                        written = true;
                    }
                } catch (Exception error) {
                    Log.w(TAG, "Archivio non salvato", error);
                }
                final boolean ok = written;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        done(ok, ok ? "Archivio salvato." : "Non sono riuscito a salvare il file. Riprova.");
                    }
                });
            }
        }).start();
    }

    private synchronized void closeArchive() {
        if (out == null) return;
        try {
            out.close();
        } catch (IOException error) {
            failed = true;
        }
        out = null;
    }

    /** L'archivio è completo: lo si condivide o lo si salva dove vuole chi usa l'app. */
    private void deliver(String action) {
        if (failed || archive == null || !archive.isFile()) {
            done(false, "Non sono riuscito a preparare il file: controlla lo spazio libero sul telefono.");
            return;
        }
        try {
            if ("look".equals(action)) {
                // una foto da cercare in rete: chi usa l'app sceglie a chi darla (Google Lens)
                startActivity(Intent.createChooser(send("image/jpeg"), "Cerca con Google Lens"));
                done(true, "");
            } else if ("save".equals(action)) {
                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("application/zip");
                intent.putExtra(Intent.EXTRA_TITLE, archive.getName());
                startActivityForResult(intent, SAVE);
            } else {
                int flags = PendingIntent.FLAG_UPDATE_CURRENT;
                if (Build.VERSION.SDK_INT >= 31) flags |= 0x02000000; // PendingIntent.FLAG_MUTABLE
                PendingIntent picked = PendingIntent.getBroadcast(this, 0, new Intent(this, ShareReceiver.class), flags);
                startActivity(Intent.createChooser(send("application/zip"), "Porta le visite sul PC", picked.getIntentSender()));
                done(true, "");
            }
        } catch (ActivityNotFoundException error) {
            done(false, "Su questo telefono non trovo un'app adatta.");
        }
    }

    /** La richiesta di condivisione del file preparato dalla pagina. */
    private Intent send(String type) {
        Uri uri = Files.uri(archive);
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType(type);
        send.putExtra(Intent.EXTRA_STREAM, uri);
        send.setClipData(ClipData.newRawUri(archive.getName(), uri));
        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return send;
    }

    private String version() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception error) {
            return "";
        }
    }

    private static File file(String path) {
        return path == null ? null : new File(path);
    }

    private static void removeOld(File folder, long age) {
        File[] files = folder.listFiles();
        if (files == null) return;
        for (File one : files) {
            if (System.currentTimeMillis() - one.lastModified() > age) one.delete();
        }
    }

    /** Quello che la pagina può chiedere al telefono. */
    private final class Bridge {
        @JavascriptInterface
        public void begin(String name) {
            synchronized (MainActivity.this) {
                closeArchive();
                failed = false;
                File folder = new File(getCacheDir(), Files.ARCHIVES);
                folder.mkdirs();
                removeOld(folder, DAY);
                archive = new File(folder, Files.safe(name) ? name : "artesia-dal-telefono.zip");
                try {
                    // un file nuovo: chi stesse ancora leggendo quello di prima non viene disturbato
                    archive.delete();
                    out = new FileOutputStream(archive);
                } catch (IOException error) {
                    failed = true;
                }
            }
        }

        @JavascriptInterface
        public void write(String base64) {
            synchronized (MainActivity.this) {
                if (failed || out == null) return;
                try {
                    out.write(Base64.decode(base64, Base64.DEFAULT));
                } catch (IOException error) {
                    failed = true;
                } catch (IllegalArgumentException error) {
                    failed = true;
                }
            }
        }

        @JavascriptInterface
        public void finish(final String action) {
            closeArchive();
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    deliver(action);
                }
            });
        }

        @JavascriptInterface
        public String recovered() {
            File photo = recovered;
            recovered = null;
            return photo == null ? "" : "pending/" + photo.getName();
        }

        @JavascriptInterface
        public String version() {
            return MainActivity.this.version();
        }

        /** Lo schermo resta acceso mentre si scarica un catalogo. */
        @JavascriptInterface
        public void keepAwake(final boolean on) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                    else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                }
            });
        }
    }

    private final class Chooser extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            answer(null);
            chooser = callback;
            boolean images = false;
            for (String type : params.getAcceptTypes()) images |= type.startsWith("image/");
            try {
                if (images && params.isCaptureEnabled()) openCamera();
                else openPicker(images, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            } catch (ActivityNotFoundException error) {
                answer(null);
                Toast.makeText(MainActivity.this, "Su questo telefono non trovo un'app adatta.", Toast.LENGTH_LONG).show();
            }
            return true;
        }
    }

    /** I soli siti a cui la pagina si può collegare: il catalogo libero delle opere. */
    static boolean catalog(Uri url) {
        String host = url.getHost();
        return "https".equals(url.getScheme())
                && ("www.wikidata.org".equals(host) || "query.wikidata.org".equals(host) || "query-next.wikidata.org".equals(host)
                        || "commons.wikimedia.org".equals(host) || "upload.wikimedia.org".equals(host)
                        || "thumb.wikimedia.org".equals(host));
    }

    /**
     * Le pagine escono dall'APK. In rete vanno solo le richieste di dati al catalogo, mai come
     * pagina da mostrare: i collegamenti si aprono nel browser.
     */
    private final class Pages extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (HOST.equals(url.getHost())) return serve(url.getPath());
            if (catalog(url) && !request.isForMainFrame()) return null;
            String scheme = url.getScheme();
            return "http".equals(scheme) || "https".equals(scheme) ? missing() : null;
        }

        @Override
        @SuppressWarnings("deprecation")
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            Uri uri = Uri.parse(url);
            if (HOST.equals(uri.getHost())) return false;
            if ("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (ActivityNotFoundException error) {
                    Toast.makeText(MainActivity.this, "Su questo telefono non trovo un browser.", Toast.LENGTH_LONG).show();
                }
            }
            return true;
        }
    }

    WebResourceResponse serve(String path) {
        String root = "/assets/www/";
        if (path == null || !path.startsWith(root) || path.contains("..")) return missing();
        String name = path.substring(root.length());
        try {
            InputStream in;
            if (name.startsWith("pending/")) {
                String photo = name.substring("pending/".length());
                if (!Files.safe(photo)) return missing();
                in = new FileInputStream(new File(new File(getCacheDir(), Files.PHOTOS), photo));
            } else {
                in = getAssets().open("www/" + name);
            }
            String type = Files.type(name);
            boolean text = type.startsWith("text/") || type.endsWith("json") || type.endsWith("xml");
            return new WebResourceResponse(type, text ? "UTF-8" : null, in);
        } catch (IOException error) {
            return missing();
        }
    }

    private static WebResourceResponse missing() {
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                new HashMap<String, String>(), new ByteArrayInputStream(new byte[0]));
    }
}
