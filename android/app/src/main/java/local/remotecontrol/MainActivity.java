package local.remotecontrol;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.preference.PreferenceManager;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int CURRENT_VERSION_CODE = 6;
    private static final String DEFAULT_SERVER = "100.91.7.76:8090";
    private static final String DEFAULT_KEY = "lbt0118";
    private WebView web;
    private LinearLayout form;
    private String server;
    private SharedPreferences prefs;
    private int currentVc;
    private boolean pendingInstall;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = PreferenceManager.getDefaultSharedPreferences(this);
        server = prefs.getString("server", DEFAULT_SERVER);
        String key = prefs.getString("key", DEFAULT_KEY);
        buildWebView("http://" + server + "/?key=" + key);
        checkUpdate();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (pendingInstall) {
            pendingInstall = false;
            if (getPackageManager().canRequestPackageInstalls()) installApk();
        }
    }

    private void checkUpdate() {
        new Thread(() -> {
            try {
                java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                        new java.net.URL("http://" + server + "/api/app/version").openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(8000);
                java.io.BufferedReader r = new java.io.BufferedReader(
                        new java.io.InputStreamReader(c.getInputStream(), "UTF-8"));
                StringBuilder sb = new StringBuilder();
                String ln;
                while ((ln = r.readLine()) != null) sb.append(ln);
                org.json.JSONObject j = new org.json.JSONObject(sb.toString());
                int vc = j.optInt("version_code", 0);
                currentVc = vc;
                int dismissed = prefs.getInt("dismissed_vc", 0);
                if (vc > CURRENT_VERSION_CODE && vc > dismissed) {
                    String name = j.optString("version_name", "");
                    String log = j.optString("changelog", "");
                    runOnUiThread(() -> promptUpdate(name, log));
                }
            } catch (Exception ignored) {
            }
        }).start();
    }

    private void promptUpdate(String name, String log) {
        new android.app.AlertDialog.Builder(this)
                .setTitle("发现新版本 v" + name)
                .setMessage(log)
                .setPositiveButton("更新", (d, w) -> downloadApk())
                .setNegativeButton("稍后", (d, w) -> prefs.edit().putInt("dismissed_vc", currentVc).apply())
                .show();
    }

    private void downloadApk() {
        android.app.DownloadManager.Request r = new android.app.DownloadManager.Request(
                android.net.Uri.parse("http://" + server + "/api/app/apk"));
        r.setDestinationInExternalFilesDir(this, null, "update.apk");
        r.setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        android.app.DownloadManager dm = (android.app.DownloadManager) getSystemService(DOWNLOAD_SERVICE);
        long id = dm.enqueue(r);
        prefs.edit().putInt("dismissed_vc", currentVc).apply();
        android.content.BroadcastReceiver receiver = new android.content.BroadcastReceiver() {
            @Override
            public void onReceive(Context ctx, android.content.Intent intent) {
                if (android.app.DownloadManager.ACTION_DOWNLOAD_COMPLETE.equals(intent.getAction())
                        && intent.getLongExtra(android.app.DownloadManager.EXTRA_DOWNLOAD_ID, -1) == id) {
                    unregisterReceiver(this);
                    installApk();
                }
            }
        };
        registerReceiver(receiver, new android.content.IntentFilter(
                android.app.DownloadManager.ACTION_DOWNLOAD_COMPLETE));
    }

    private void installApk() {
        if (!getPackageManager().canRequestPackageInstalls()) {
            pendingInstall = true;
            Toast.makeText(this, "请先允许本应用安装未知应用,再点更新", Toast.LENGTH_LONG).show();
            startActivity(new android.content.Intent(
                    android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    android.net.Uri.parse("package:" + getPackageName()))
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
            return;
        }
        android.net.Uri u = android.net.Uri.parse("content://local.remotecontrol.fileprovider/update.apk");
        android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW);
        i.setDataAndType(u, "application/vnd.android.package-archive");
        i.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION | android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "拉起安装器失败: " + e, Toast.LENGTH_LONG).show();
        }
    }

    private void buildForm(SharedPreferences prefs, String server) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0f1115"));
        root.setGravity(Gravity.CENTER);
        root.setPadding(48, 48, 48, 48);

        EditText serverField = new EditText(this);
        serverField.setHint("服务器地址,如 192.168.31.220:8090");
        serverField.setText(server.isEmpty() ? "192.168.31.220:8090" : server);
        serverField.setInputType(InputType.TYPE_CLASS_TEXT);
        serverField.setTextColor(Color.WHITE);
        serverField.setHintTextColor(Color.parseColor("#8b93a3"));

        EditText keyField = new EditText(this);
        keyField.setHint("唯一密钥");
        keyField.setInputType(InputType.TYPE_CLASS_TEXT);
        keyField.setTextColor(Color.WHITE);
        keyField.setHintTextColor(Color.parseColor("#8b93a3"));

        Button go = new Button(this);
        go.setText("连接");
        go.setBackgroundColor(Color.parseColor("#4f8cff"));
        go.setTextColor(Color.WHITE);
        go.setOnClickListener(v -> {
            String s = serverField.getText().toString().trim();
            String k = keyField.getText().toString().trim();
            if (s.isEmpty() || k.isEmpty()) {
                Toast.makeText(this, "服务器和密钥都要填", Toast.LENGTH_SHORT).show();
                return;
            }
            prefs.edit().putString("server", s).putString("key", k).apply();
            buildWebView("http://" + s + "/?key=" + k);
        });

        root.addView(serverField, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(keyField, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(go, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(root);
    }

    private void buildWebView(String url) {
        web = new WebView(this);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        web.setBackgroundColor(Color.parseColor("#0f1115"));
        web.setWebViewClient(new android.webkit.WebViewClient() {
            @Override
            public void onReceivedError(android.webkit.WebView v, int code, String desc, String url) {
                runOnUiThread(() -> buildForm(prefs, server));
            }
        });
        web.loadUrl(url);
        setContentView(web);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}