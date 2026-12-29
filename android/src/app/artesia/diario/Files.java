package app.artesia.diario.b;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;

/**
 * Presta alle altre app (fotocamera, Dropbox, posta…) solo due cartelle temporanee: la foto
 * che si sta scattando e l'archivio per il PC. Ogni accesso va concesso di volta in volta.
 */
public class Files extends ContentProvider {
    static final String AUTHORITY = "app.artesia.diario.b.files";
    static final String PHOTOS = "foto";
    static final String ARCHIVES = "condivisi";
    /** copie dei file scelti nel telefono, con un prefisso "numero_" davanti al nome */
    static final String PICKED = "scelti";

    static Uri uri(File file) {
        return new Uri.Builder().scheme("content").authority(AUTHORITY)
                .appendPath(file.getParentFile().getName()).appendPath(file.getName()).build();
    }

    /** Un nome di file semplice, senza percorsi. */
    static boolean safe(String name) {
        return name != null && name.matches("[A-Za-z0-9][A-Za-z0-9._-]*");
    }

    /** Riduce un nome qualsiasi a un nome di file semplice. */
    static String clean(String name) {
        String simple = name == null ? "" : name.replaceAll("[^A-Za-z0-9._-]+", "-").replaceAll("^[._-]+", "");
        if (simple.length() > 80) simple = simple.substring(simple.length() - 80).replaceAll("^[._-]+", "");
        return simple.length() == 0 ? "file" : simple;
    }

    static String type(String name) {
        String end = name.substring(name.lastIndexOf('.') + 1).toLowerCase(java.util.Locale.ROOT);
        if (end.equals("html")) return "text/html";
        if (end.equals("js")) return "text/javascript";
        if (end.equals("css")) return "text/css";
        if (end.equals("json")) return "application/json";
        if (end.equals("svg")) return "image/svg+xml";
        if (end.equals("png")) return "image/png";
        if (end.equals("jpg") || end.equals("jpeg")) return "image/jpeg";
        if (end.equals("webp")) return "image/webp";
        if (end.equals("woff2")) return "font/woff2";
        if (end.equals("zip")) return "application/zip";
        return "application/octet-stream";
    }

    private File find(Uri uri) {
        List<String> parts = uri.getPathSegments();
        if (parts.size() != 2 || !safe(parts.get(1))) return null;
        String folder = parts.get(0);
        if (!folder.equals(PHOTOS) && !folder.equals(ARCHIVES) && !folder.equals(PICKED)) return null;
        return new File(new File(getContext().getCacheDir(), folder), parts.get(1));
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public String getType(Uri uri) {
        File file = find(uri);
        return file == null ? null : type(file.getName());
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        File file = find(uri);
        if (file == null) return null;
        String name = file.getName();
        if (PICKED.equals(file.getParentFile().getName())) name = name.substring(name.indexOf('_') + 1);
        String[] columns = projection != null ? projection
                : new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        Object[] row = new Object[columns.length];
        for (int i = 0; i < columns.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(columns[i])) row[i] = name;
            else if (OpenableColumns.SIZE.equals(columns[i])) row[i] = file.length();
        }
        MatrixCursor cursor = new MatrixCursor(columns, 1);
        cursor.addRow(row);
        return cursor;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File file = find(uri);
        if (file == null) throw new FileNotFoundException(String.valueOf(uri));
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.parseMode(mode));
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] args) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] args) {
        return 0;
    }
}
