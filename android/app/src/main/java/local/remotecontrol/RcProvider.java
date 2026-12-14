package local.remotecontrol;

import android.content.ContentProvider;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;

public class RcProvider extends ContentProvider {
    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Cursor query(Uri uri, String[] p, String s, String[] sa, String so) {
        return null;
    }

    @Override
    public String getType(Uri uri) {
        return "application/vnd.android.package-archive";
    }

    @Override
    public Uri insert(Uri uri, android.content.ContentValues v) {
        return null;
    }

    @Override
    public int delete(Uri uri, String s, String[] sa) {
        return 0;
    }

    @Override
    public int update(Uri uri, android.content.ContentValues v, String s, String[] sa) {
        return 0;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) {
        File dir = getContext().getExternalFilesDir(null);
        try {
            return ParcelFileDescriptor.open(new File(dir, "update.apk"), ParcelFileDescriptor.MODE_READ_ONLY);
        } catch (Exception e) {
            return null;
        }
    }
}