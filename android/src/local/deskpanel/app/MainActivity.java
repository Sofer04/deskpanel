package local.deskpanel.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.SeekBar;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private SharedPreferences prefs;
    private FrameLayout root;
    private WebView web;
    private View connectionForm;
    private LinearLayout offline;
    private TextView offlineTitle;
    private TextView offlineText;
    private String origin;
    private String pendingUrl;
    private boolean loadingFailed;
    private boolean showingConnection;
    private boolean resumed;
    private boolean needsPairing;
    private boolean pageLoaded;
    private final Runnable retry = new Runnable() {
        @Override public void run() {
            if (resumed && !showingConnection && loadingFailed && pendingUrl != null) loadPanel(false);
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("deskpanel", MODE_PRIVATE);
        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.surface));
        setContentView(root);
        createWebView();
        createOfflineView();
        if (!handleIntent(getIntent())) {
            String saved = prefs.getString("origin", "");
            try {
                Connection connection = Connection.parse(saved, false);
                origin = connection.origin;
                pendingUrl = connection.url;
                loadPanel(true);
            } catch (IllegalArgumentException e) { showConnection(null); }
        }
    }

    private void createWebView() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.surface));
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSafeBrowsingEnabled(true);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setUserAgentString(settings.getUserAgentString() + " DeskPanelAndroid/1.0");
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (!request.isForMainFrame()) return false;
                Uri target = request.getUrl();
                if ("deskpanel".equals(target.getScheme())) {
                    if ("settings".equals(target.getHost()) && sameOrigin(view.getUrl())) showMenu();
                    return true;
                }
                if (sameOrigin(target.toString())) return false;
                if (request.hasGesture() && ("https".equals(target.getScheme()) || "http".equals(target.getScheme()))) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, target)); } catch (Exception ignored) { }
                }
                return true;
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (!loadingFailed && sameOrigin(url)) {
                    pageLoaded = true;
                    offline.setVisibility(View.GONE);
                    if (!showingConnection) web.setVisibility(View.VISIBLE);
                    CookieManager.getInstance().flush();
                }
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && sameOrigin(request.getUrl().toString())) showOffline();
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse error) {
                if (sameOrigin(request.getUrl().toString()) && "/api/state".equals(request.getUrl().getPath())
                    && error.getStatusCode() == 401 && !showingConnection) {
                    needsPairing = true;
                    showConnection("Подключение нужно подтвердить заново. На телефоне откройте панель в Chrome и нажмите «Открыть приложение».");
                }
            }
            @Override public void onReceivedSslError(WebView view, SslErrorHandler ssl, SslError error) {
                ssl.cancel();
                showOffline();
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(-1,-1));
    }

    private boolean sameOrigin(String url) {
        if (url == null || origin == null) return false;
        try {
            Uri a = Uri.parse(origin), b = Uri.parse(url);
            int port = b.getPort() == -1 ? 80 : b.getPort();
            return "http".equals(b.getScheme()) && a.getHost().equals(b.getHost()) && a.getPort() == port
                && b.getUserInfo() == null;
        } catch (Exception e) { return false; }
    }

    private boolean handleIntent(Intent intent) {
        if (intent == null) return false;
        String text = null;
        Uri uri = intent.getData();
        if (Intent.ACTION_VIEW.equals(intent.getAction()) && uri != null
            && "deskpanel".equals(uri.getScheme()) && "connect".equals(uri.getHost())) text = uri.getQueryParameter("url");
        if (Intent.ACTION_SEND.equals(intent.getAction()) && "text/plain".equals(intent.getType())) text = intent.getStringExtra(Intent.EXTRA_TEXT);
        if (text == null) return false;
        connect(text);
        // Remove the token-bearing intent from the Activity; it is not saved in preferences.
        intent.setData(null);
        intent.removeExtra(Intent.EXTRA_TEXT);
        return true;
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    private void connect(String value) {
        try {
            Connection connection = Connection.parse(value, true);
            origin = connection.origin;
            pendingUrl = connection.url;
            needsPairing = false;
            prefs.edit().putString("origin", origin).apply();
            ((InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(root.getWindowToken(),0);
            loadPanel(true);
        } catch (IllegalArgumentException e) { showConnection(e.getMessage()); }
    }

    private void showConnection(String message) {
        handler.removeCallbacks(retry);
        showingConnection = true;
        web.setVisibility(View.GONE);
        offline.setVisibility(View.GONE);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setSystemUiVisibility(0);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
        WindowManager.LayoutParams window = getWindow().getAttributes();
        window.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
        getWindow().setAttributes(window);
        if (connectionForm != null) root.removeView(connectionForm);
        connectionForm = getLayoutInflater().inflate(R.layout.connect, root, false);
        root.addView(connectionForm, new FrameLayout.LayoutParams(-1,-1));
        EditText input = connectionForm.findViewById(R.id.connection_url);
        TextView error = connectionForm.findViewById(R.id.connection_error);
        if (message != null) { error.setText(message); error.setVisibility(View.VISIBLE); }
        connectionForm.findViewById(R.id.connect_button).setOnClickListener(v -> connect(input.getText().toString()));
        input.setOnEditorActionListener((v, action, event) -> { connect(input.getText().toString()); return true; });
        View cancel = connectionForm.findViewById(R.id.cancel_button);
        cancel.setVisibility(origin != null && !needsPairing ? View.VISIBLE : View.GONE);
        cancel.setOnClickListener(v -> loadPanel(true));
    }

    private void loadPanel(boolean showLoading) {
        handler.removeCallbacks(retry);
        showingConnection = false;
        loadingFailed = false;
        pageLoaded = false;
        if (connectionForm != null) { root.removeView(connectionForm); connectionForm = null; }
        web.setVisibility(View.VISIBLE);
        if (showLoading) {
            offlineTitle.setText("Подключение к ПК");
            offlineText.setText("Подождите несколько секунд…");
            offline.setVisibility(View.VISIBLE);
        }
        applyScreen();
        web.loadUrl(pendingUrl);
    }

    private void createOfflineView() {
        offline = new LinearLayout(this);
        offline.setOrientation(LinearLayout.VERTICAL);
        offline.setGravity(android.view.Gravity.CENTER);
        int padding = getResources().getDimensionPixelSize(R.dimen.screen_padding);
        offline.setPadding(padding,padding,padding,padding);
        offline.setBackgroundColor(getColor(R.color.surface));
        offlineTitle = new TextView(this);
        offlineTitle.setTextSize(24);
        offlineTitle.setTextColor(getColor(R.color.on_surface));
        offline.addView(offlineTitle);
        offlineText = new TextView(this);
        offlineText.setTextSize(16);
        offlineText.setTextColor(getColor(R.color.on_surface_variant));
        offlineText.setGravity(android.view.Gravity.CENTER);
        LinearLayout.LayoutParams body = new LinearLayout.LayoutParams(-1,-2);
        body.topMargin = getResources().getDimensionPixelSize(R.dimen.item_gap);
        offline.addView(offlineText, body);
        Button retryButton = new Button(this);
        retryButton.setText("Повторить подключение");
        retryButton.setAllCaps(false);
        retryButton.setOnClickListener(v -> loadPanel(true));
        LinearLayout.LayoutParams control = new LinearLayout.LayoutParams(-2,-2);
        control.topMargin = padding;
        offline.addView(retryButton,control);
        Button change = new Button(this);
        change.setText("Сменить ПК");
        change.setAllCaps(false);
        change.setOnClickListener(v -> showConnection(null));
        offline.addView(change);
        root.addView(offline,new FrameLayout.LayoutParams(-1,-1));
        offline.setVisibility(View.GONE);
    }

    private void showOffline() {
        if (showingConnection) return;
        loadingFailed = true;
        pageLoaded = false;
        web.setVisibility(View.INVISIBLE);
        offlineTitle.setText("Нет связи с ПК");
        offlineText.setText("Проверьте Wi-Fi и программу DeskPanel на компьютере. Подключение повторяется автоматически.");
        offline.setVisibility(View.VISIBLE);
        handler.removeCallbacks(retry);
        if (resumed) handler.postDelayed(retry,5000);
    }

    @SuppressWarnings("deprecation") private void applyScreen() {
        if (showingConnection) return;
        boolean keep = prefs.getBoolean("keep_screen",true);
        if (keep) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setRequestedOrientation(prefs.getBoolean("landscape",true)
            ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE : ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT);
        WindowManager.LayoutParams params = getWindow().getAttributes();
        params.screenBrightness = prefs.getFloat("brightness",.35f);
        if (Build.VERSION.SDK_INT >= 28) params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_NEVER;
        getWindow().setAttributes(params);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    private void showMenu() {
        String[] items = {"Сменить ПК", "Обновить панель", "Повернуть экран", "Яркость экрана",
            prefs.getBoolean("keep_screen",true) ? "Не выключать экран: включено" : "Не выключать экран: выключено",
            "Открыть в браузере", "Выйти"};
        new AlertDialog.Builder(this).setTitle("DeskPanel").setItems(items,(dialog,which)->{
            switch(which) {
                case 0: showConnection(null); break;
                case 1: loadPanel(true); break;
                case 2: prefs.edit().putBoolean("landscape",!prefs.getBoolean("landscape",true)).apply(); applyScreen(); break;
                case 3: showBrightness(); break;
                case 4: prefs.edit().putBoolean("keep_screen",!prefs.getBoolean("keep_screen",true)).apply(); applyScreen(); break;
                case 5: try { startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(origin+"/"))); } catch(Exception ignored) { } break;
                case 6: finish(); break;
            }
        }).setNegativeButton("Закрыть",null).show();
    }

    private void showBrightness() {
        SeekBar slider = new SeekBar(this);
        slider.setMax(95);
        slider.setProgress(Math.round(prefs.getFloat("brightness",.35f)*100)-5);
        slider.setContentDescription("Яркость экрана от 5 до 100 процентов");
        int pad = getResources().getDimensionPixelSize(R.dimen.item_gap);
        slider.setPadding(pad,pad,pad,pad);
        slider.setMinimumHeight(getResources().getDimensionPixelSize(R.dimen.touch_target));
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s,int progress,boolean fromUser) {
                if (fromUser) { prefs.edit().putFloat("brightness",(progress+5)/100f).apply(); applyScreen(); }
            }
            @Override public void onStartTrackingTouch(SeekBar s) { }
            @Override public void onStopTrackingTouch(SeekBar s) { }
        });
        new AlertDialog.Builder(this).setTitle("Яркость экрана").setView(slider).setPositiveButton("Готово",null).show();
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        web.onResume();
        web.resumeTimers();
        applyScreen();
        if (loadingFailed) handler.postDelayed(retry,1000);
    }

    @Override protected void onPause() {
        resumed = false;
        handler.removeCallbacks(retry);
        CookieManager.getInstance().flush();
        web.onPause();
        web.pauseTimers();
        super.onPause();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused && !showingConnection) applyScreen();
    }

    @Override protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        root.removeView(web);
        web.destroy();
        super.onDestroy();
    }
}
