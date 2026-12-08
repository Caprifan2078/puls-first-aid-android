package com.puls.firstaid.rebuild;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.AssetFileDescriptor;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.Gravity;
import android.view.KeyEvent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.EditText;
import android.text.TextWatcher;
import android.text.Editable;
import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONException;
import org.json.JSONTokener;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Locale;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.util.Log;
import android.view.ViewGroup;
import android.view.WindowManager;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.util.Collections;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import androidx.webkit.WebViewAssetLoader;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;

public final class MainActivity extends Activity {
    private static final String START_URL = "https://appassets.androidplatform.net/assets/index.html";
    private static final int PICK_FILE = 2049;
    private WebView web;
    private View startupPanel;
    private OfflineGuideSpeech guideSpeech;
    private boolean qaHoldStartup;
    private ValueCallback<Uri[]> uploadCallback;
    private WebViewAssetLoader loader;
    private int readyGeneration;
    private long startupTraceStart;
    private boolean startupPageFinished;

    private void traceStartup(String phase) {
        Log.i("PULS_QA", "STARTUP_PHASE:" + readyGeneration + ":" + phase + ":"
                + (SystemClock.elapsedRealtime() - startupTraceStart));
    }
    private boolean foreground;
    private boolean emergencyAwake;
    private String lastAppUrl = START_URL;
    private boolean uiReady;
    private boolean nativeFallback;
    private boolean fallbackEnglish = false;
    private boolean nativeLanguagePending;
    private String fallbackNumber = "112";
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private JSONArray fallbackPages;
    private String fallbackTopic = "";
    private String fallbackQuery = "";
    private int fallbackPage;
    private FallbackGuideIndex fallbackIndex;

    private void updateScreenAwake() {
        if (foreground && emergencyAwake) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private boolean isAppPage(String url) {
        Uri uri = Uri.parse(url == null ? "" : url);
        return "https".equals(uri.getScheme()) && "appassets.androidplatform.net".equalsIgnoreCase(uri.getHost())
                && (uri.getPort() == -1 || uri.getPort() == 443) && "/assets/index.html".equals(uri.getPath());
    }

    private void checkUiReady(WebView view, int generation, int attempt) {
        if (qaHoldStartup || uiReady || view != web || generation != readyGeneration || isFinishing() || isDestroyed()) return;
        final boolean syncing = nativeLanguagePending;
        final String language = fallbackEnglish ? "en" : "ru";
        String check = "(function(){if(document.readyState==='loading'||!document.querySelector('#app h1')||!document.querySelector('#nav a'))return false;";
        android.content.SharedPreferences prefs = getSharedPreferences("puls_emergency", MODE_PRIVATE);
        String snapshot = prefs.getString("settings_snapshot", "");
        if (!snapshot.isEmpty()) {
            long revision = prefs.getLong("settings_revision", -1);
            // These are independently persisted emergency fields, not parsed from
            // the possibly damaged snapshot. JS may repair only a matching, nonolder local copy.
            String emergency = "{rev:"+revision+",lang:"+JSONObject.quote(prefs.getString("lang",""))
                    +",num:"+JSONObject.quote(prefs.getString("num",""))+",languagePending:"+syncing+"}";
            check += "if(typeof store==='undefined')return false;"
                    + "if(!store.recoverNativeSnapshot("+JSONObject.quote(snapshot)+","+emergency+"))return 'settings:'+store.nativeRecoveryStatus();";
        }
        if (syncing) {
            // The language is a fixed allowlisted literal, never arbitrary user text.
            check += "if(typeof state==='undefined'||typeof route!=='function'||typeof saveEmergencyPreference!=='function')return false;"
                    + "var changed=state.lang!=='"+language+"';"
                    + "if(!saveEmergencyPreference('lang','"+language+"'))return false;"
                    + "if(changed)route(true);"
                    + "if(document.documentElement.lang!=='"+language+"')return false;";
        }
        check += "return true;})()";
        view.evaluateJavascript(check, result -> {
            if (uiReady || view != web || generation != readyGeneration || isFinishing() || isDestroyed()) return;
            if ("true".equals(result)) {
                if (syncing && nativeLanguagePending) {
                    nativeLanguagePending=false;
                    getSharedPreferences("puls_emergency", MODE_PRIVATE).edit().remove("native_lang_pending").apply();
                    Log.i("PULS_QA","NATIVE_LANGUAGE_SYNC:"+language);
                }
                uiReady = true;
                revealReadyWeb(view);
                // The hidden page must never overwrite durable emergency settings.
                view.evaluateJavascript("if(typeof flushInitialRecent==='function')flushInitialRecent();if(typeof store!=='undefined')store.syncNativeSnapshot();if(typeof notifyEmergencyAwake==='function')notifyEmergencyAwake();", null);
                traceStartup("ui_ready");
                Log.i("PULS_QA", "UI_READY:true");
            }
            else if (attempt < 30) {
                // Log only a fixed reason code, never the number, language, revision or snapshot.
                if (attempt == 0 || attempt == 5 || attempt == 10) {
                    if (result != null && result.matches("\"settings:(native-context-missing|local-missing-or-malformed|local-invalid|revision-invalid|local-older|emergency-conflict|write-or-render-failed|unknown)\""))
                        Log.w("PULS_QA", "SETTINGS_RECOVERY_BLOCKED:" + result);
                    else Log.w("PULS_QA", "UI_READY_PENDING");
                }
                view.postDelayed(() -> checkUiReady(view, generation, attempt + 1), 1000);
            }
            else { Log.e("PULS_QA", "UI_READY:false"); showNativeFallback(); }
        });
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        loader = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();
        String saved = state == null ? null : state.getString("puls_route");
        lastAppUrl = safeAppRoute(saved);
        android.content.SharedPreferences prefs = getSharedPreferences("puls_emergency", MODE_PRIVATE);
        fallbackEnglish = state == null ? "en".equals(prefs.getString("lang","ru")) : state.getBoolean("fallback_en");
        fallbackNumber = EmergencySettings.safeNumber(prefs.getString("num","112"));
        nativeLanguagePending = prefs.getBoolean("native_lang_pending",false);
        // Debug-only emulator hooks; production builds cannot activate them via intents.
        qaHoldStartup = (getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0
                && getIntent().getBooleanExtra("puls_qa_hold_startup", false);
        if ((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0
                && getIntent().getBooleanExtra("puls_qa_native_fallback", false)) {
            fallbackEnglish = false;
            fallbackTopic = "cpr";
            showNativeFallback();
        } else if (state != null && state.getBoolean("native_fallback")) {
            fallbackTopic = state.getString("fallback_topic", "");
            fallbackQuery = state.getString("fallback_query", "");
            fallbackPage = state.getInt("fallback_page", 0);
            showNativeFallback();
        } else startWeb(lastAppUrl);
    }

    private String safeAppRoute(String url) {
        if (!isAppPage(url)) return START_URL;
        String hash = Uri.parse(url).getEncodedFragment();
        if (hash == null || hash.isEmpty()) return START_URL;
        return AppRoute.isAllowed(hash)
                ? START_URL + "#" + hash : START_URL;
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        out.putString("puls_route", safeAppRoute(web == null ? lastAppUrl : web.getUrl()));
        out.putBoolean("native_fallback", nativeFallback);
        out.putBoolean("fallback_en", fallbackEnglish);
        out.putString("fallback_topic", fallbackTopic);
        // Oversized pasted text must not inflate Activity state/Binder transactions.
        out.putString("fallback_query", fallbackQuery.length()<=FallbackGuideIndex.MAX_QUERY_LENGTH?fallbackQuery:"");
        out.putInt("fallback_page", fallbackPage);
        super.onSaveInstanceState(out);
    }

    private void setSafeContent(View content) {
        if (Build.VERSION.SDK_INT >= 35) {
            // Android 15/16 enforce edge-to-edge for this target SDK.
            // Keep SOS, navigation and search above system bars and the keyboard.
            FrameLayout frame = new FrameLayout(this);
            frame.setBackgroundColor(0xFF091923);
            frame.addView(content, new FrameLayout.LayoutParams(-1, -1));
            // Install the decor before requesting a window insets controller:
            // PhoneWindow.getInsetsController() can dereference a null DecorView
            // during Activity.onCreate on API 35 (observed in recovery CI).
            getWindow().getDecorView();
            getWindow().setDecorFitsSystemWindows(false);
            frame.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            });
            setContentView(frame);
            frame.post(() -> {
                if (!frame.isAttachedToWindow() || isFinishing() || isDestroyed()) return;
                WindowInsetsController controller = frame.getWindowInsetsController();
                if (controller != null) controller.setSystemBarsAppearance(0,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS |
                        WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
                frame.requestApplyInsets();
            });
        } else setContentView(content);
    }

    private void createWebView() {
        web = new WebView(this);
        web.setBackgroundColor(0xFF091923);
        FrameLayout host = new FrameLayout(this);
        // Hide the loading view visually and from accessibility without disabling
        // WebView's virtual descendants; the startup panel owns interaction until ready.
        web.setVisibility(View.INVISIBLE);
        web.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        host.addView(web, new FrameLayout.LayoutParams(-1, -1));
        ScrollView startupScroll = new ScrollView(this);
        startupScroll.setFillViewport(true);
        startupScroll.setBackgroundColor(0xFF091923);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(20),dp(20),dp(20),dp(20));
        startupScroll.addView(panel, new ScrollView.LayoutParams(-1,-2));
        nativeHeading(nativeText(panel,tr("ПУЛЬС","PULS"),30));
        Button call = nativeButton(panel,dialerLabel(),this::openFallbackDialer);
        styleDialer(call);
        nativeText(panel,emergencyNumberNote(),16);
        nativeButton(panel,tr("Открыть офлайн-инструкции сейчас","Open offline guides now"),this::showNativeFallback);
        nativeText(panel,tr("Загрузка основного справочника…","Loading the main guide…"),18);
        startupScroll.setClickable(true);
        startupPanel = startupScroll;
        host.addView(startupScroll,new FrameLayout.LayoutParams(-1,-1));
        setSafeContent(host);
        traceStartup("panel_ready");
        Log.i("PULS_QA","STARTUP_EMERGENCY_READY");
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setMediaPlaybackRequiresUserGesture(true);
        emergencyAwake = false;
        updateScreenAwake();
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(web, "PulsDisplay",
                    Collections.singleton("https://appassets.androidplatform.net"),
                    (view, message, origin, isMainFrame, reply) -> {
                        if (view != web || !uiReady || !isMainFrame || !isAppPage(view.getUrl())) return;
                        String data = message.getData();
                        if (data != null && data.startsWith("settings:")) {
                            rememberSettingsSnapshot(data.substring(9));
                        } else if ("speech:stop".equals(data)) {
                            stopGuideSpeech();
                        } else if (data != null && data.startsWith("speech:")) {
                            speakWebGuideStep(view, data);
                        } else if ("on".equals(data) || "off".equals(data)) {
                            emergencyAwake = "on".equals(data);
                            updateScreenAwake();
                        } else if (data != null && data.startsWith("lang:")) {
                            String lang = data.substring(5);
                            // Ignore the old WebView preference until the explicit native choice is applied.
                            if (!nativeLanguagePending && EmergencySettings.validLanguage(lang)) rememberFallbackLanguage(lang);
                        } else if (data != null && data.startsWith("num:")) {
                            String number = data.substring(4);
                            if (EmergencySettings.validNumber(number) && !number.equals(fallbackNumber)) {
                                fallbackNumber = number;
                                getSharedPreferences("puls_emergency", MODE_PRIVATE).edit().putString("num", number).apply();
                            }
                        }
                    });
        }
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String path = uri.getPath();
                if ("https".equals(uri.getScheme()) && "appassets.androidplatform.net".equalsIgnoreCase(uri.getHost())
                        && (uri.getPort() == -1 || uri.getPort() == 443)
                        && path != null && path.matches("/assets/media/(?:firstaid|review)/[a-z0-9-]+\\.mp4")) {
                    return serveLocalVideo(request, path.substring("/assets/".length()));
                }
                WebResourceResponse response = loader.shouldInterceptRequest(uri);
                if (response != null) return response;
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked", java.util.Collections.emptyMap(), new java.io.ByteArrayInputStream(new byte[0]));
            }
            @Override public void doUpdateVisitedHistory(WebView view, String url, boolean reload) {
                if (view == web && isAppPage(url)) {
                    String next = safeAppRoute(url);
                    if (!next.equals(lastAppUrl)) stopGuideSpeech();
                    lastAppUrl = next;
                }
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (view == web && isAppPage(url)) {
                    if (!startupPageFinished) {
                        startupPageFinished = true;
                        traceStartup("page_finished");
                    }
                    checkUiReady(view, readyGeneration, 0);
                }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (isAppPage(uri.toString())) return false;
                try {
                    if (!request.isForMainFrame() || !request.hasGesture()) return true;
                    stopGuideSpeech();
                    if ("tel".equalsIgnoreCase(uri.getScheme()) && uri.getSchemeSpecificPart().matches("\\+?[0-9]{2,7}")) {
                        startActivity(new Intent(Intent.ACTION_DIAL, uri));
                    } else if ("https".equalsIgnoreCase(uri.getScheme()) || "http".equalsIgnoreCase(uri.getScheme())) {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                    }
                } catch (ActivityNotFoundException ex) {
                    Toast.makeText(MainActivity.this, "Нет приложения для открытия ссылки", Toast.LENGTH_SHORT).show();
                }
                return true;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, android.webkit.WebResourceError error) {
                if (request.isForMainFrame() && view == web) {
                    Log.e("PULS_QA", "Main page failed: " + error.getDescription());
                    uiHandler.post(() -> { if (view == web) showNativeFallback(); });
                }
            }
            @Override public boolean onRenderProcessGone(WebView view, android.webkit.RenderProcessGoneDetail detail) {
                ViewGroup parent = (ViewGroup) view.getParent();
                if (parent != null) parent.removeView(view);
                view.destroy();
                if (view != web || isFinishing() || isDestroyed()) return true;
                readyGeneration++;
                if (uploadCallback != null) {
                    uploadCallback.onReceiveValue(null);
                    uploadCallback = null;
                }
                web = null;
                dismissStartupPanel();
                // Do not impose a second loading delay during an emergency.
                showNativeFallback();
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (uploadCallback != null) uploadCallback.onReceiveValue(null);
                uploadCallback = callback;
                try {
                    Intent intent = params.createIntent();
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    startActivityForResult(intent, PICK_FILE);
                    return true;
                } catch (Exception ex) {
                    uploadCallback = null;
                    callback.onReceiveValue(null);
                    return true;
                }
            }
        });
    }


    private void dismissStartupPanel() {
        View panel = startupPanel;
        startupPanel = null;
        if (panel != null && panel.getParent() instanceof ViewGroup)
            ((ViewGroup) panel.getParent()).removeView(panel);
    }

    private void revealReadyWeb(WebView view) {
        // Only the generation-checked readiness callback may reveal this view.
        view.setVisibility(View.VISIBLE);
        dismissStartupPanel();
        view.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED);
    }

    private void startWeb(String url) {
        stopGuideSpeech();
        // Record the requested route before WebView construction can fail.
        lastAppUrl = safeAppRoute(url);
        nativeFallback = false;
        fallbackTopic = "";
        uiReady = false;
        final int generation = ++readyGeneration;
        startupTraceStart = SystemClock.elapsedRealtime();
        startupPageFinished = false;
        Log.i("PULS_QA", "STARTUP_PHASE:" + generation + ":web_start:0");
        try {
            createWebView();
            traceStartup("web_created");
            web.loadUrl(lastAppUrl);
            traceStartup("load_dispatched");
            // Covers a hung renderer that never invokes onPageFinished or evaluateJavascript.
            uiHandler.postDelayed(() -> {
                if (generation == readyGeneration && !uiReady && !isFinishing() && !isDestroyed()) showNativeFallback();
            }, qaHoldStartup ? 60000 : 15000);
        } catch (RuntimeException ex) {
            Log.e("PULS_QA", "WebView startup failed", ex);
            showNativeFallback();
        }
    }

    private void showNativeFallback() {
        if (isFinishing() || isDestroyed()) return;
        ++readyGeneration;
        qaHoldStartup = false;
        dismissStartupPanel();
        if (uploadCallback != null) { uploadCallback.onReceiveValue(null); uploadCallback = null; }
        WebView old = web;
        web = null;
        if (old != null) {
            if (old.getParent() instanceof ViewGroup) ((ViewGroup) old.getParent()).removeView(old);
            old.destroy();
        }
        if (!nativeFallback && fallbackTopic.isEmpty()) {
            String fragment = Uri.parse(lastAppUrl).getFragment();
            if (fragment != null && fragment.startsWith("/topic/")) fallbackTopic = fragment.substring(7);
        }
        nativeFallback = true;
        emergencyAwake = false;
        updateScreenAwake();
        Log.w("PULS_QA", "NATIVE_FALLBACK");
        renderNativeFallback();
    }

    private JSONArray readLocalArray(String name) throws Exception {
        try (InputStream input = getAssets().open(name);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int n;
            while ((n = input.read(buffer)) != -1) out.write(buffer, 0, n);
            Object parsed = new JSONTokener(new String(out.toByteArray(), StandardCharsets.UTF_8)).nextValue();
            if (!(parsed instanceof JSONArray)) throw new IOException("Invalid local array: "+name);
            JSONArray rows=(JSONArray) parsed;
            if (rows.length()==0) throw new IOException("Empty local array: "+name);
            return rows;
        }
    }

    private JSONArray localFallbackPages() throws Exception {
        if (fallbackPages != null) return fallbackPages;
        // Publish only after validation; a failed read must remain retryable.
        fallbackPages=readLocalArray("fallback-guides.json");
        Log.i("PULS_QA","NATIVE_DATABASE_READY:"+fallbackPages.length());
        return fallbackPages;
    }

    private java.util.List<FallbackGuideIndex.Phrase> localFallbackPhrases(
            java.util.List<FallbackGuideIndex.Entry> entries) {
        try {
            JSONArray groups=readLocalArray("fallback-search-phrases.json");
            java.util.HashSet<String> known=new java.util.HashSet<>();
            for(FallbackGuideIndex.Entry entry:entries) known.add(entry.id);
            ArrayList<FallbackGuideIndex.Phrase> phrases=new ArrayList<>();
            for(int i=0;i<groups.length();i++) {
                JSONArray group=groups.getJSONArray(i);
                if(group.length()!=2) throw new IOException("Invalid phrase group");
                JSONArray ids=group.getJSONArray(0), texts=group.getJSONArray(1);
                ArrayList<String> targets=new ArrayList<>();
                for(int j=0;j<ids.length();j++) {
                    String id=ids.getString(j);
                    if(!known.contains(id) || targets.contains(id)) throw new IOException("Invalid phrase target");
                    targets.add(id);
                }
                if(targets.isEmpty() || texts.length()==0) throw new IOException("Empty phrase group");
                for(int j=0;j<texts.length();j++) phrases.add(new FallbackGuideIndex.Phrase(texts.getString(j),targets));
            }
            Log.i("PULS_QA","NATIVE_PHRASES_READY:"+phrases.size());
            return phrases;
        } catch(Exception ex) {
            // The canonical guides and literal search stay available even if
            // the independent phrase asset is missing or damaged.
            Log.w("PULS_QA","Native phrase index unavailable; using literal search",ex);
            return Collections.emptyList();
        }
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    /** A small, app-private recovery mirror survives renderer/process loss. */
    private void rememberSettingsSnapshot(String raw) {
        if (raw.length() > 25000 || nativeLanguagePending) return;
        try {
            JSONObject envelope = new JSONObject(raw);
            JSONObject values = envelope.getJSONObject("values");
            long revision = envelope.optLong("rev", -1);
            String language = values.getString("lang"), number = values.getString("num");
            if (envelope.getInt("schema") != 1 || revision < 0 || revision > 9007199254740991L
                    || !EmergencySettings.validLanguage(language) || !EmergencySettings.validNumber(number)) return;
            android.content.SharedPreferences prefs = getSharedPreferences("puls_emergency", MODE_PRIVATE);
            long previous = prefs.getLong("settings_revision", -1);
            if (revision < previous) return;
            if (revision == previous && raw.equals(prefs.getString("settings_snapshot", ""))) return;
            if (revision == previous) return; // conflicting generation cannot replace the durable copy
            if (prefs.edit().putString("settings_snapshot",raw).putLong("settings_revision",revision)
                    .putString("lang",language).putString("num",number).commit()) {
                fallbackNumber=number;
                boolean english="en".equals(language);
                if (english!=fallbackEnglish) stopGuideSpeech();
                fallbackEnglish=english;
                Log.i("PULS_QA","SETTINGS_MIRROR_SAVED");
            } else Log.w("PULS_QA","SETTINGS_MIRROR_FAILED");
        } catch (JSONException ex) {
            Log.w("PULS_QA","SETTINGS_MIRROR_INVALID");
        }
    }

    private void rememberFallbackLanguage(String language) {
        boolean english = "en".equals(language);
        if (english == fallbackEnglish) return;
        stopGuideSpeech();
        fallbackEnglish = english;
        getSharedPreferences("puls_emergency", MODE_PRIVATE).edit().putString("lang", language).apply();
    }
    private String tr(String ru, String en) { return fallbackEnglish ? en : ru; }
    private String dialerLabel() { return fallbackNumber + tr(" · Открыть набор номера"," · Open dialer"); }
    private String emergencyNumberNote() {
        return tr("Используй этот номер только если он действует в твоём регионе. Иначе набери местный экстренный номер вручную.",
                "Use this number only where it is valid. Otherwise dial the local emergency number manually.");
    }
    private static final int NATIVE_SURFACE = 0xFF112733;
    private static final int NATIVE_BORDER = 0xFF34535E;
    private static final int NATIVE_TEXT = 0xFFF1F6F8;
    private static final int NATIVE_MUTED = 0xFFB7CDD4;
    private static final int NATIVE_ACCENT = 0xFF55DEC5;

    private GradientDrawable nativeShape(int fill, int border, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(radius));
        shape.setStroke(dp(1), border);
        return shape;
    }

    private void styleNativeButton(Button button, int fill, int border, int text) {
        GradientDrawable surface = nativeShape(fill, border, 12);
        GradientDrawable mask = nativeShape(0xFFFFFFFF, 0xFFFFFFFF, 12);
        button.setBackgroundTintList(null);
        button.setBackground(new RippleDrawable(ColorStateList.valueOf(0x30FFFFFF), surface, mask));
        button.setTextColor(new ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},
                new int[]{NATIVE_MUTED,text}));
        button.setStateListAnimator(null);
        button.setPadding(dp(14),dp(10),dp(14),dp(10));
    }

    private void styleDialer(Button button) {
        styleNativeButton(button,0xFFB91C1C,0xFFE45C63,0xFFFFFFFF);
        button.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
    }

    private void nativeHeading(TextView view) {
        view.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        if (Build.VERSION.SDK_INT >= 28) view.setAccessibilityHeading(true);
    }

    private TextView nativeText(LinearLayout parent, String value, int sp) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(sp);
        text.setTextColor(sp <= 16 ? NATIVE_MUTED : NATIVE_TEXT);
        text.setLineSpacing(dp(2),1.08f);
        text.setPadding(0, dp(5), 0, dp(5));
        parent.addView(text, new LinearLayout.LayoutParams(-1, -2));
        return text;
    }
    private Button nativeButton(LinearLayout parent, String label, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setMinHeight(dp(56));
        button.setMinimumWidth(dp(48));
        button.setTextSize(15);
        styleNativeButton(button,NATIVE_SURFACE,NATIVE_BORDER,NATIVE_TEXT);
        button.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams layout=new LinearLayout.LayoutParams(-1,-2);
        layout.setMargins(0,dp(3),0,dp(3));
        parent.addView(button,layout);
        return button;
    }

    private void stopGuideSpeech() { if (guideSpeech != null) guideSpeech.stop(); }

    private void speakWebGuideStep(WebView view, String message) {
        if (!foreground || nativeFallback || !uiReady || view != web || isFinishing() || isDestroyed()) return;
        String route = Uri.parse(view.getUrl()).getEncodedFragment();
        GuideSpeechCommand command = GuideSpeechCommand.parse(message, route, fallbackEnglish?"en":"ru");
        if (command == null) return;
        try {
            JSONArray pages = localFallbackPages();
            for (int i=0;i<pages.length();i++) {
                JSONObject page=pages.optJSONObject(i);
                if (page==null || !command.topic.equals(page.optString("id"))) continue;
                JSONArray steps=page.optJSONArray("ru".equals(command.language)?"stepsRu":"stepsEn");
                if (steps!=null && command.validIndex(steps.length())) speakGuideStep(steps.optString(command.index));
                return;
            }
        } catch (Exception ex) {
            Log.w("PULS_QA","Canonical speech step unavailable",ex);
            notifySpeechUnavailable();
        }
    }

    private void notifySpeechUnavailable() {
        if (foreground && !isFinishing() && !isDestroyed())
            Toast.makeText(this,tr("Офлайн-озвучивание недоступно. Проверь установленный голос Android; инструкция доступна текстом.","Offline speech unavailable. Check your installed Android voice; the guide remains available as text."),Toast.LENGTH_LONG).show();
    }

    private void speakGuideStep(String text) {
        if (!foreground || isFinishing() || isDestroyed()) return;
        if (guideSpeech == null) guideSpeech = new OfflineGuideSpeech(this, this::notifySpeechUnavailable);
        guideSpeech.play(text,fallbackEnglish?"en":"ru");
    }

    private void renderNativeFallback() {
        stopGuideSpeech();
        emergencyAwake = false;
        updateScreenAwake();
        try {
            buildNativeFallback();
        } catch (RuntimeException ex) {
            Log.e("PULS_QA", "Native screen construction failed", ex);
            // A last-resort native dialer remains available if normal widgets fail.
            LinearLayout panel = new LinearLayout(this);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setPadding(dp(20),dp(20),dp(20),dp(20));
            panel.setBackgroundColor(0xFF091923);
            nativeText(panel,tr("Справочник недоступен","Guide unavailable"),24);
            nativeButton(panel,dialerLabel(),this::openFallbackDialer);
            nativeText(panel,emergencyNumberNote(),18);
            setSafeContent(panel);
        }
    }

    private void openFallbackDialer() {
        stopGuideSpeech();
        try { startActivity(new Intent(Intent.ACTION_DIAL, Uri.parse("tel:"+EmergencySettings.safeNumber(fallbackNumber)))); }
        catch (ActivityNotFoundException ex) { Toast.makeText(this,tr("Открой телефон вручную.","Open your phone dialer manually."),Toast.LENGTH_LONG).show(); }
    }

    private void buildNativeFallback() {
        Log.i("PULS_QA","NATIVE_LAYOUT_START");
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF091923);
        LinearLayout emergencyBar = new LinearLayout(this);
        emergencyBar.setOrientation(LinearLayout.VERTICAL);
        emergencyBar.setPadding(dp(16), dp(4), dp(16), dp(4));
        root.addView(emergencyBar, new LinearLayout.LayoutParams(-1, -2));
        Button dialer = nativeButton(emergencyBar, dialerLabel(), this::openFallbackDialer);
        styleDialer(dialer);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(0xFF091923);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(8), dp(16), dp(20));
        scroll.addView(box, new ScrollView.LayoutParams(-1, -2));
        setSafeContent(root);
        Log.i("PULS_QA","NATIVE_LAYOUT_ATTACHED");
        nativeHeading(nativeText(box, tr("ПУЛЬС · Резервный режим","PULS · Backup mode"), 20));
        nativeText(box, emergencyNumberNote(), 16);
        Log.i("PULS_QA","NATIVE_CONTROLS_READY");
        try {
            JSONArray pages = localFallbackPages();
            JSONObject selected = null;
            for (int i=0;i<pages.length();i++) {
                JSONObject page=pages.optJSONObject(i);
                if (page!=null && page.optString("id").equals(fallbackTopic)) { selected=page; break; }
            }
            if (selected != null) {
                emergencyAwake = "critical".equals(selected.optString("level"));
                updateScreenAwake();
                nativeButton(box, tr("Все инструкции","All guides"), () -> { fallbackTopic=""; renderNativeFallback(); });
                nativeHeading(nativeText(box, selected.optString(tr("ru","en")), 24));
                JSONArray steps=selected.optJSONArray(tr("stepsRu","stepsEn"));
                if (steps!=null && steps.length()>0) {
                    nativeButton(emergencyBar,tr("Остановить озвучивание","Stop speech"),this::stopGuideSpeech);
                    for(int i=0;i<steps.length();i++) {
                        final String exactStep = steps.optString(i);
                        LinearLayout stepCard=new LinearLayout(this);
                        stepCard.setOrientation(LinearLayout.VERTICAL);
                        stepCard.setBackground(nativeShape(NATIVE_SURFACE,NATIVE_BORDER,14));
                        stepCard.setPadding(dp(14),dp(8),dp(14),dp(8));
                        LinearLayout.LayoutParams cardParams=new LinearLayout.LayoutParams(-1,-2);
                        cardParams.setMargins(0,dp(5),0,dp(5));
                        box.addView(stepCard,cardParams);
                        TextView step=nativeText(stepCard,(i+1)+". "+exactStep,20);
                        step.setTextColor(NATIVE_TEXT);
                        Button audio=nativeButton(stepCard,tr("Озвучить шаг ","Read step ")+(i+1),()->speakGuideStep(exactStep));
                        styleNativeButton(audio,0xFF173342,NATIVE_BORDER,NATIVE_ACCENT);
                    }
                }
                TextView avoid=nativeText(box,tr("Чего нельзя делать","What to avoid"),22);
                nativeHeading(avoid);
                avoid.setTextColor(0xFFFFA9AE);
                nativeText(box,selected.optString(tr("avoidRu","avoidEn")),20);
                nativeText(box,tr("Озвучивание: только при наличии установленного офлайн-голоса Android. Не откладывай помощь ради аудио.","Speech requires an installed offline Android voice. Do not delay assistance for audio."),16);
                addNativeModeTools(box,false);
                Log.i("PULS_QA","NATIVE_GUIDE_READY:"+selected.optString("id")+":"+(steps==null?0:steps.length()));
                return;
            }
            fallbackTopic="";
            nativeText(box,tr("Текст доступен офлайн. Фото и видео — в основном режиме.","Text is available offline. Photos and videos are in the main mode."),16);
            EditText search = new EditText(this);
            search.setSingleLine(true);
            search.setTextColor(0xFFF1F6F8);
            search.setHintTextColor(0xFFB7CDD4);
            search.setHint(tr("Ожог, порез, боль…","Burn, cut, pain…"));
            search.setContentDescription(tr("Поиск инструкций","Search guides"));
            search.setBackground(nativeShape(NATIVE_SURFACE,NATIVE_BORDER,12));
            search.setPadding(dp(14),dp(10),dp(14),dp(10));
            search.setTextSize(17);
            search.setText(fallbackQuery);
            search.setMinHeight(dp(56));
            search.setInputType(android.text.InputType.TYPE_CLASS_TEXT);
            search.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH
                    | android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
            search.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(160)});
            box.addView(search,new LinearLayout.LayoutParams(-1,-2));
            Button clearSearch = nativeButton(box, tr("Очистить поиск","Clear search"), () -> {
                search.setText("");
                fallbackPage=0;
            });
            clearSearch.setVisibility(search.length()>0?View.VISIBLE:View.GONE);
            search.setOnEditorActionListener((v, actionId, event) -> {
                boolean enter=event!=null && event.getKeyCode()==KeyEvent.KEYCODE_ENTER && event.getAction()==KeyEvent.ACTION_DOWN;
                if(actionId!=android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH && !enter) return false;
                android.view.inputmethod.InputMethodManager ime = (android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE);
                if(ime!=null) ime.hideSoftInputFromWindow(search.getWindowToken(),0);
                search.clearFocus();
                return true;
            });
            addNativeModeTools(box,true);
            TextView results = nativeText(box,"",16);
            results.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            nativeText(box,tr("Поиск не ставит диагноз.","Search is not a diagnosis."),16);
            LinearLayout pagination = new LinearLayout(this);
            pagination.setOrientation(LinearLayout.HORIZONTAL);
            box.addView(pagination,new LinearLayout.LayoutParams(-1,-2));
            LinearLayout list=new LinearLayout(this);
            list.setOrientation(LinearLayout.VERTICAL);
            box.addView(list,new LinearLayout.LayoutParams(-1,-2));
            if(fallbackIndex==null){
                ArrayList<FallbackGuideIndex.Entry> entries=new ArrayList<>();
                for(int i=0;i<pages.length();i++){
                    JSONObject p=pages.optJSONObject(i);
                    if(p!=null)entries.add(new FallbackGuideIndex.Entry(p.optString("id"),p.optString("ru"),p.optString("en"),p.optString("aliases"),p.optString("level")));
                }
                fallbackIndex=new FallbackGuideIndex(entries,localFallbackPhrases(entries));
            }
            final Runnable[] refresh=new Runnable[1];
            Button prev=nativeButton(pagination,tr("Назад","Previous"),()->{fallbackPage--;refresh[0].run();});
            prev.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1f));
            Button next=nativeButton(pagination,tr("Далее","Next"),()->{fallbackPage++;refresh[0].run();});
            next.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1f));
            refresh[0]=()->{
                list.removeAllViews();
                fallbackQuery=search.getText().toString();
                clearSearch.setVisibility(fallbackQuery.isEmpty()?View.GONE:View.VISIBLE);
                java.util.List<FallbackGuideIndex.Entry> matches=fallbackIndex.find(fallbackQuery);
                fallbackPage=FallbackGuideIndex.clampPage(fallbackPage,matches.size());
                int total=FallbackGuideIndex.pageCount(matches.size());
                results.setText(fallbackQuery.length()>FallbackGuideIndex.MAX_QUERY_LENGTH
                        ?tr("Слишком длинный запрос. Сократи его до 512 символов.","Query is too long. Shorten it to 512 characters.")
                        :matches.isEmpty()?tr("Нет совпадений","No matches"):
                        tr("Найдено: ","Found: ")+matches.size()+" · "+tr("Страница ","Page ")+(fallbackPage+1)+"/"+total);
                pagination.setVisibility(total>1?View.VISIBLE:View.GONE);
                prev.setEnabled(fallbackPage>0);
                next.setEnabled(fallbackPage+1<total);
                for(FallbackGuideIndex.Entry entry:FallbackGuideIndex.page(matches,fallbackPage)){
                    Button row=nativeButton(list,(entry.critical?"SOS · ":entry.priority==1?tr("Срочно · ","Urgent · "):"")+(fallbackEnglish?entry.en:entry.ru),()->{fallbackTopic=entry.id;renderNativeFallback();});
                    row.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
                    row.setTextSize(16);
                    if(entry.critical) styleNativeButton(row,0xFF30232C,0xFF80505A,0xFFFFCED0);
                    else if(entry.priority==1) styleNativeButton(row,NATIVE_SURFACE,NATIVE_BORDER,0xFFFFD07E);
                }
            };
            search.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after){}
                public void onTextChanged(CharSequence s,int start,int before,int count){fallbackPage=0;refresh[0].run();}
                public void afterTextChanged(Editable e){}
            });
            refresh[0].run();
        } catch (Exception ex) {
            Log.e("PULS_QA","Native guide fallback unavailable",ex);
            nativeText(box,tr("Не удалось прочитать локальный справочник. Используй телефон для вызова помощи.","Could not read the local guide. Use the phone to call for help."),20);
        }
    }

    private void addNativeModeTools(LinearLayout box, boolean compactBrowse) {
        LinearLayout tools=new LinearLayout(this);
        android.content.res.Configuration config=getResources().getConfiguration();
        // Full-width controls on narrow screens and at enlarged system text sizes.
        boolean horizontal=compactBrowse && config.screenWidthDp>=360 && config.fontScale<=1.2f;
        tools.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        box.addView(tools,new LinearLayout.LayoutParams(-1,-2));
        Button retry=nativeButton(tools,tr("Повторить запуск","Retry main screen"),()->{
            startWeb(fallbackTopic.isEmpty()?START_URL+"#/sos":START_URL+"#/topic/"+fallbackTopic);
        });
        Button language=nativeButton(tools,tr("English","Русский"),()->{
            rememberFallbackLanguage(fallbackEnglish?"ru":"en");
            nativeLanguagePending=true;
            getSharedPreferences("puls_emergency", MODE_PRIVATE).edit().putBoolean("native_lang_pending",true).apply();
            renderNativeFallback();
        });
        if(horizontal) {
            LinearLayout.LayoutParams retryParams=new LinearLayout.LayoutParams(0,-2,2f);
            retryParams.setMargins(0,dp(3),dp(4),dp(3));
            retry.setLayoutParams(retryParams);
            LinearLayout.LayoutParams languageParams=new LinearLayout.LayoutParams(0,-2,1f);
            languageParams.setMargins(dp(4),dp(3),0,dp(3));
            language.setLayoutParams(languageParams);
        }
    }

    private static WebResourceResponse emptyVideoResponse(int status, String reason, Map<String,String> headers) {
        return new WebResourceResponse("text/plain", "UTF-8", status, reason, headers, new ByteArrayInputStream(new byte[0]));
    }

    /** Local assets only; seek with a bounded stream rather than loading the entire video into RAM. */
    private WebResourceResponse serveLocalVideo(WebResourceRequest request, String path) {
        Map<String,String> headers = new HashMap<>();
        headers.put("Accept-Ranges", "bytes");
        headers.put("Cache-Control", "no-store");
        String method = request.getMethod();
        if (!"GET".equals(method) && !"HEAD".equals(method)) {
            headers.put("Allow", "GET, HEAD");
            return emptyVideoResponse(405, "Method Not Allowed", headers);
        }
        String rangeHeader = null;
        for (Map.Entry<String,String> entry : request.getRequestHeaders().entrySet()) {
            if ("Range".equalsIgnoreCase(entry.getKey())) rangeHeader = entry.getValue();
        }
        AssetFileDescriptor fd = null;
        InputStream stream = null;
        try {
            fd = getAssets().openFd(path);
            long size = fd.getLength();
            MediaByteRange range;
            try {
                range = MediaByteRange.parse(rangeHeader, size);
            } catch (IllegalArgumentException invalid) {
                headers.put("Content-Range", "bytes */" + size);
                headers.put("Content-Length", "0");
                return emptyVideoResponse(416, "Range Not Satisfiable", headers);
            }
            headers.put("Content-Length", Long.toString(range.length()));
            if (range.partial) headers.put("Content-Range", "bytes " + range.start + "-" + range.end + "/" + size);
            if ("HEAD".equals(method)) {
                return new WebResourceResponse("video/mp4", null, range.partial ? 206 : 200,
                        range.partial ? "Partial Content" : "OK", headers, new ByteArrayInputStream(new byte[0]));
            }
            stream = fd.createInputStream();
            fd = null; // The auto-closing stream owns the descriptor.
            InputStream bounded = range.webViewBody(stream);
            WebResourceResponse response = new WebResourceResponse("video/mp4", null, range.partial ? 206 : 200,
                    range.partial ? "Partial Content" : "OK", headers, bounded);
            stream = null; // WebView owns the response body.
            return response;
        } catch (IOException | RuntimeException ex) {
            Log.w("PULS_QA", "Local video unavailable", ex);
            headers.remove("Content-Range");
            headers.put("Content-Length", "0");
            return emptyVideoResponse(404, "Not Found", headers);
        } finally {
            if (stream != null) try { stream.close(); } catch (IOException ignored) { }
            if (fd != null) try { fd.close(); } catch (IOException ignored) { }
        }
    }

    @Override protected void onPause() {
        stopGuideSpeech();
        foreground = false;
        updateScreenAwake();
        if (web != null) {
            web.evaluateJavascript("typeof pauseAidVideos==='function' && pauseAidVideos()", null);
            web.onPause();
        }
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume();
        foreground = true;
        updateScreenAwake();
        if (web != null) {
            web.onResume();
            web.evaluateJavascript("typeof notifyEmergencyAwake==='function' && notifyEmergencyAwake()", null);
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == PICK_FILE && uploadCallback != null) {
            uploadCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            uploadCallback = null;
        }
    }
    @Override public void onBackPressed() {
        stopGuideSpeech();
        if (nativeFallback && !fallbackTopic.isEmpty()) { fallbackTopic = ""; renderNativeFallback(); return; }
        if (nativeFallback && (!fallbackQuery.isEmpty() || fallbackPage > 0)) { fallbackQuery = ""; fallbackPage = 0; renderNativeFallback(); return; }
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
    @Override protected void onDestroy() {
        if (guideSpeech != null) { guideSpeech.close(); guideSpeech = null; }
        if (uploadCallback != null) uploadCallback.onReceiveValue(null);
        readyGeneration++;
        dismissStartupPanel();
        uiHandler.removeCallbacksAndMessages(null);
        foreground = false;
        emergencyAwake = false;
        updateScreenAwake();
        WebView old = web;
        web = null;
        if (old != null) {
            if (old.getParent() instanceof ViewGroup) ((ViewGroup) old.getParent()).removeView(old);
            old.destroy();
        }
        super.onDestroy();
    }
}
