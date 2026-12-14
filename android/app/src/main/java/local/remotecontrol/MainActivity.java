package local.remotecontrol;

import android.app.Activity;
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
    private WebView web;
    private LinearLayout form;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        SharedPreferences prefs = PreferenceManager.getDefaultSharedPreferences(this);
        String server = prefs.getString("server", "");
        String key = prefs.getString("key", "");
        if (server.isEmpty() || key.isEmpty()) {
            buildForm(prefs, server);
        } else {
            buildWebView("http://" + server + "/?key=" + key);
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
        keyField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
        keyField.setTextColor(Color.WHITE);
        keyField.setHintTextColor(Color.parseColor("#8b93a3"));

        Button go = new Button(this);
        go.setText("连接");
        go.setBackgroundColor(Color.parseColor("#4f8cff"));
        go.setTextColor(Color.WHITE);
        go.setOnClickListener(v -> {
            String s = serverField.getText().toString().trim();
            String k = keyField.getText().toString().trim().toUpperCase();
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
        web.loadUrl(url);
        setContentView(web);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}