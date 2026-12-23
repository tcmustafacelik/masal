package app.masal.mobil;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.Environment;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Masal'ın Android kabuğu: canlı uygulamayı (GitHub Pages) kendi penceresinde açar. İçerik oradan geldiği için Masal
 *  güncellenince APK yenilenmez. Kabuğun işi: parmak izi kilidi, geri tuşu, dış sayfaları Chrome'da açma, pano, dosya
 *  kaydetme, bağlantı linkini alma. Anahtar, şifre ya da bakiye görmez. */
public class MainActivity extends Activity {
    static final String HOST = "tcmustafacelik.github.io", BASE = "https://" + HOST + "/masal/";
    static final long LOCK_AFTER = 60_000;
    static final int REQ_FILE = 1, REQ_LOCK = 2;
    private static final Pattern LINK = Pattern.compile("https://tcmustafacelik\\.github\\.io/masal/(?:index\\.html)?#((?:bag=)?[\\w-]{20,4000})");

    private FrameLayout root;
    private WebView web;
    private LinearLayout cover;      // kilit / açılış / bağlantı yok ekranı (sayfanın üstünü örter)
    private TextView coverText;
    private Button coverBtn;
    private SharedPreferences prefs;
    private ValueCallback<Uri[]> fileCb;
    private CancellationSignal bio;
    private boolean unlocked, asking, loaded, failed, slow;
    private final Runnable slowly = () -> { slow = true; refresh(); };
    private long leftAt, backAt, crashAt;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("masal", MODE_PRIVATE);
        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.bg));
        root.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets i = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(in.getSystemWindowInsetLeft(), in.getSystemWindowInsetTop(), in.getSystemWindowInsetRight(), in.getSystemWindowInsetBottom());
            return in.consumeSystemWindowInsets();
        });
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        setContentView(root);
        makeWeb();
        makeCover();
        paintBars((getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES);
        if (Build.VERSION.SDK_INT >= 33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, this::back);
        unlocked = b != null && b.getBoolean("unlocked");
        String link = linkOf(getIntent());
        if (link != null) open(link);
        else if (b == null || web.restoreState(b) == null) load(BASE);
        hideRecents();
        refresh();
    }

    private void makeWeb() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.bg));
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setDefaultFocusHighlightEnabled(false);  // tuşla gezinince Android bütün sayfayı griye boyuyordu
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setTextZoom(100);  // yazı boyu uygulamanın kendi ayarından; telefonun büyük yazı ayarı satırları taşırmasın
        web.addJavascriptInterface(new Bridge(), "MasalApk");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (inApp(u)) return false;
                if (r.isForMainFrame()) external(u.toString());
                return true;  // köprü yalnız Masal sayfasına açık: başka adres bu pencerede hiç yüklenmez
            }
            @Override public void onPageFinished(WebView v, String url) { if (!failed) { loaded = true; refresh(); } }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) { failed = true; loaded = false; refresh(); }
            }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                root.removeView(web); web.destroy(); loaded = false;
                failed = crashAt > 0 && SystemClock.elapsedRealtime() - crashAt < 120_000;  // arka arkaya çökerse kendiliğinden denemez, düğme çıkar
                crashAt = SystemClock.elapsedRealtime();
                makeWeb(); root.removeView(web); root.addView(web, 0);
                if (!failed) load(BASE);
                refresh();
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                try { startActivityForResult(Intent.createChooser(i, "Dosya seç"), REQ_FILE); }
                catch (ActivityNotFoundException e) { fileCb = null; return false; }
                return true;
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
    }

    private void load(String url) {
        failed = slow = false;
        root.removeCallbacks(slowly);
        root.postDelayed(slowly, 25_000);
        web.loadUrl(url);
    }

    private static boolean inApp(Uri u) {
        String p = u.getPath();
        return "https".equals(u.getScheme()) && HOST.equals(u.getHost()) && p != null && (p.equals("/masal") || p.startsWith("/masal/"));
    }

    /** Dış sayfa: önce Chrome, yoksa telefonun tarayıcısı. intent:// adresinden yalnız https adresi alınır, başka uygulama komutu çalışmaz. */
    private void external(String url) {
        try {
            if (url.startsWith("intent:")) {
                Intent p = Intent.parseUri(url, Intent.URI_INTENT_SCHEME);
                url = p.getDataString();
            }
            Uri u = Uri.parse(url == null ? "" : url);
            if (!"https".equals(u.getScheme()) && !"market".equals(u.getScheme())) return;
            Intent i = new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            String h = u.getHost() == null ? "" : u.getHost();
            if ("https".equals(u.getScheme()) && !h.equals("link.trustwallet.com") && !h.equals("play.google.com")) {
                try { startActivity(new Intent(i).setPackage("com.android.chrome")); return; } catch (ActivityNotFoundException e) { /* Chrome yok */ }
            }
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "Sayfa açılamadı: tarayıcı bulunamadı", Toast.LENGTH_LONG).show();
        }
    }

    // ---------- bağlantı linki ----------
    private String linkOf(Intent i) {
        if (i == null) return null;
        String t = Intent.ACTION_SEND.equals(i.getAction()) ? i.getStringExtra(Intent.EXTRA_TEXT)
                 : Intent.ACTION_VIEW.equals(i.getAction()) ? i.getDataString() : null;
        Matcher m = t == null ? null : LINK.matcher(t);
        return m != null && m.find() ? m.group(1) : null;
    }
    private void open(String key) { loaded = false; load(BASE + "?b=" + System.currentTimeMillis() + "#" + key); refresh(); }
    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        String l = linkOf(i);
        if (l != null) open(l);
        else if (Intent.ACTION_SEND.equals(i.getAction())) Toast.makeText(this, "Bu bir Masal bağlantı linki değil", Toast.LENGTH_LONG).show();
    }

    // ---------- kilit ve örtü ----------
    private boolean lockOn() { return prefs.getBoolean("lock", true) && getSystemService(KeyguardManager.class).isDeviceSecure(); }
    private void hideRecents() { if (Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(!lockOn()); }  // son uygulamalarda bakiye görünmesin

    private void paintBars(boolean dark) {
        int c = dark ? 0xFF232842 : 0xFFE8EBFC;
        root.setBackgroundColor(c);
        getWindow().setStatusBarColor(c);
        getWindow().setNavigationBarColor(c);
        if (Build.VERSION.SDK_INT >= 30) {
            int m = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(dark ? 0 : m, m);
            return;
        }
        View dv = getWindow().getDecorView();
        int f = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        dv.setSystemUiVisibility(dark ? dv.getSystemUiVisibility() & ~f : dv.getSystemUiVisibility() | f);
    }

    private void makeCover() {
        float d = getResources().getDisplayMetrics().density;
        cover = new LinearLayout(this);
        cover.setOrientation(LinearLayout.VERTICAL);
        cover.setGravity(Gravity.CENTER);
        cover.setBackgroundColor(getColor(R.color.bg));
        cover.setClickable(true);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        logo.setClipToOutline(true);
        logo.setOutlineProvider(new android.view.ViewOutlineProvider() {
            @Override public void getOutline(View v, android.graphics.Outline o) { o.setRoundRect(0, 0, v.getWidth(), v.getHeight(), 22 * d); }
        });
        cover.addView(logo, new LinearLayout.LayoutParams((int) (96 * d), (int) (96 * d)));
        coverText = new TextView(this);
        coverText.setTextColor(getColor(R.color.muted));
        coverText.setTextSize(15);
        coverText.setGravity(Gravity.CENTER);
        coverText.setPadding((int) (32 * d), (int) (18 * d), (int) (32 * d), (int) (18 * d));
        cover.addView(coverText);
        coverBtn = new Button(this);
        coverBtn.setAllCaps(false);
        coverBtn.setTextSize(15);
        coverBtn.setTextColor(Color.WHITE);
        coverBtn.setTypeface(Typeface.DEFAULT_BOLD);
        coverBtn.setStateListAnimator(null);
        GradientDrawable g = new GradientDrawable();
        g.setColor(0xFF5B5FD6);
        g.setCornerRadius(12 * d);
        coverBtn.setBackground(g);
        coverBtn.setOnClickListener(v -> { if (lockOn() && !unlocked) ask(); else { load(BASE); refresh(); } });
        cover.addView(coverBtn, new LinearLayout.LayoutParams((int) (200 * d), (int) (48 * d)));
        root.addView(cover, new FrameLayout.LayoutParams(-1, -1));
    }
    private void refresh() {
        boolean locked = lockOn() && !unlocked;
        cover.setVisibility(locked || !loaded ? View.VISIBLE : View.GONE);
        web.setImportantForAccessibility(locked ? View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS : View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        coverText.setText(locked ? "Masal kilitli" : failed ? "Masal'a bağlanılamadı.\nİnternetini kontrol et; bot bulutta çalışmaya devam ediyor." : slow ? "Açılması uzun sürüyor.\nBağlantı yavaş olabilir." : "Açılıyor…");
        coverBtn.setText(locked ? "Kilidi aç" : "Yeniden dene");
        coverBtn.setVisibility(locked || failed || slow ? View.VISIBLE : View.INVISIBLE);
    }
    private void opened() { asking = false; unlocked = true; refresh(); }

    private void ask() {
        if (asking) return;
        asking = true;
        if (Build.VERSION.SDK_INT >= 30) {
            bio = new CancellationSignal();
            new BiometricPrompt.Builder(this).setTitle("Masal").setSubtitle("Açmak için kimliğini doğrula")
                .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK | BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                .setConfirmationRequired(false).build()
                .authenticate(bio, getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                    @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) { opened(); }
                    @Override public void onAuthenticationError(int c, CharSequence m) { asking = false; }
                });
        } else {
            Intent i = getSystemService(KeyguardManager.class).createConfirmDeviceCredentialIntent("Masal", "Açmak için kimliğini doğrula");
            if (i == null) { opened(); return; }
            startActivityForResult(i, REQ_LOCK);
        }
    }

    // ---------- yaşam döngüsü ----------
    @Override protected void onStart() {
        super.onStart();
        if (leftAt > 0 && SystemClock.elapsedRealtime() - leftAt > LOCK_AFTER) unlocked = false;
        leftAt = 0;
        refresh();
    }
    @Override protected void onResume() {
        super.onResume();
        web.onResume();
        if (lockOn() && !unlocked) ask();
    }
    @Override protected void onPause() { web.onPause(); super.onPause(); }
    @Override protected void onStop() {
        if (unlocked) leftAt = SystemClock.elapsedRealtime();
        if (bio != null) bio.cancel();
        super.onStop();
    }
    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        web.saveState(b);
        b.putBoolean("unlocked", unlocked && isChangingConfigurations());  // yalnız açık/koyu geçişinde kilit yeniden sorulmaz
    }
    @Override protected void onDestroy() { if (fileCb != null) fileCb.onReceiveValue(null); root.removeCallbacks(slowly); root.removeAllViews(); web.destroy(); super.onDestroy(); }

    @Override protected void onActivityResult(int q, int r, Intent d) {
        if (q == REQ_FILE && fileCb != null) {
            fileCb.onReceiveValue(r == RESULT_OK && d != null && d.getData() != null ? new Uri[]{d.getData()} : null);
            fileCb = null;
        } else if (q == REQ_LOCK) { if (r == RESULT_OK) opened(); else asking = false; }
    }

    /** Geri: Masal'ın açık katmanını kapatır (backLayer); ana ekranda iki kez basınca çıkar. */
    private void back() {
        if (cover.getVisibility() == View.VISIBLE) { moveTaskToBack(true); return; }
        web.evaluateJavascript("(typeof backLayer==='function'&&backLayer())===true", v -> {
            if ("true".equals(v)) return;
            if (SystemClock.elapsedRealtime() - backAt < 2000) { moveTaskToBack(true); return; }
            backAt = SystemClock.elapsedRealtime();
            Toast.makeText(this, "Çıkmak için tekrar geri bas", Toast.LENGTH_SHORT).show();
        });
    }
    @SuppressWarnings("deprecation") @Override public void onBackPressed() { back(); }

    /** Sayfanın kullandığı telefon özellikleri (yalnız Masal sayfası yüklenir) */
    private class Bridge {
        @JavascriptInterface public String version() {
            try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return ""; }
        }
        @JavascriptInterface public String paste() {
            try {
                ClipData c = getSystemService(ClipboardManager.class).getPrimaryClip();
                return c == null || c.getItemCount() == 0 ? "" : String.valueOf(c.getItemAt(0).coerceToText(MainActivity.this));
            } catch (Exception e) { return ""; }
        }
        @JavascriptInterface public void copy(String t) { getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Masal", t)); }
        @JavascriptInterface public void share(String t) {
            runOnUiThread(() -> startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, t), "Paylaş")));
        }
        /** İndirilenler klasörüne yazar; olmazsa false */
        @JavascriptInterface public boolean save(String name, String mime, String text) {
            String n = name.replaceAll("[^\\w.-]", "_");
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues v = new ContentValues();
                    v.put(MediaStore.Downloads.DISPLAY_NAME, n);
                    v.put(MediaStore.Downloads.MIME_TYPE, mime);
                    Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                    try (OutputStream o = getContentResolver().openOutputStream(u)) { o.write(text.getBytes(StandardCharsets.UTF_8)); }
                } else {
                    File f = new File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), n);
                    try (OutputStream o = new FileOutputStream(f)) { o.write(text.getBytes(StandardCharsets.UTF_8)); }
                }
                return true;
            } catch (Exception e) { return false; }
        }
        /** "on" kilit açık, "off" kapalı, "none" telefonda ekran kilidi yok */
        @JavascriptInterface public String lock() {
            return !getSystemService(KeyguardManager.class).isDeviceSecure() ? "none" : prefs.getBoolean("lock", true) ? "on" : "off";
        }
        @JavascriptInterface public void setLock(boolean on) { prefs.edit().putBoolean("lock", on).apply(); runOnUiThread(() -> { unlocked = true; hideRecents(); refresh(); }); }
        /** Üst ve alt çubuk Masal'ın açık/koyu temasıyla aynı renkte */
        @JavascriptInterface public void bar(boolean dark) {
            runOnUiThread(() -> paintBars(dark));
        }
    }
}
