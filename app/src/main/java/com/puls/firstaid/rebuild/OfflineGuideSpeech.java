package com.puls.firstaid.rebuild;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import java.util.Set;

/** Explicit, one-step playback; main-thread state and no cloud voice selection. */
final class OfflineGuideSpeech {
    interface Status { void unavailable(); }
    private final Context context;
    private final Status status;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private TextToSpeech engine;
    private boolean ready, closed;
    private int initialization, sequence;
    private String pendingText, pendingLanguage, activeId;

    OfflineGuideSpeech(Context context, Status status) {
        this.context = context.getApplicationContext();
        this.status = status;
    }

    void play(String text, String language) {
        if (closed) return;
        stop();
        if (!GuideSpeechPolicy.validText(text, TextToSpeech.getMaxSpeechInputLength())) {
            status.unavailable(); return;
        }
        pendingText = text;
        pendingLanguage = language;
        if (ready) speakPending();
        else if (engine == null) initialize();
    }

    private void initialize() {
        final int generation = ++initialization;
        try {
            engine = new TextToSpeech(context, result -> ui.post(() -> {
                if (closed || generation != initialization) return;
                if (result != TextToSpeech.SUCCESS) { failInitialization(); return; }
                ready = true;
                try {
                    engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                        @Override public void onStart(String id) {}
                        @Override public void onDone(String id) {
                            ui.post(() -> { if (id.equals(activeId)) activeId = null; });
                        }
                        @Override public void onError(String id) {
                            ui.post(() -> {
                                if (id.equals(activeId)) { activeId = null; status.unavailable(); }
                            });
                        }
                    });
                    speakPending();
                } catch (RuntimeException ex) { failInitialization(); }
            }));
            ui.postDelayed(() -> {
                if (!closed && generation == initialization && !ready) failInitialization();
            }, 8000);
        } catch (RuntimeException ex) { failInitialization(); }
    }

    private void failInitialization() {
        boolean notify = pendingText != null;
        pendingText = pendingLanguage = activeId = null;
        releaseEngine();
        if (notify && !closed) status.unavailable();
    }

    private boolean localVoice(Voice voice, String lang) {
        return voice != null && voice.getLocale() != null
                && GuideSpeechPolicy.accepts(lang, voice.getLocale().getLanguage(),
                    voice.isNetworkConnectionRequired(), voice.getFeatures() == null ||
                    voice.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED));
    }

    private void speakPending() {
        if (pendingText == null || !ready || closed) return;
        String text = pendingText, language = pendingLanguage;
        pendingText = pendingLanguage = null;
        try {
            Set<Voice> voices = engine.getVoices();
            Voice selected = null;
            if (voices != null) for (Voice voice : voices) {
                if (!localVoice(voice, language)) continue;
                if (selected == null || voice.getQuality() > selected.getQuality() ||
                        (voice.getQuality() == selected.getQuality() &&
                         voice.getName().compareTo(selected.getName()) < 0)) selected = voice;
            }
            if (selected == null || engine.setVoice(selected) != TextToSpeech.SUCCESS ||
                    !localVoice(engine.getVoice(), language)) { status.unavailable(); return; }
            activeId = "guide-" + (++sequence);
            if (engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, activeId) != TextToSpeech.SUCCESS) {
                activeId = null; status.unavailable();
            }
        } catch (RuntimeException ex) { activeId = null; status.unavailable(); }
    }

    void stop() {
        pendingText = pendingLanguage = activeId = null;
        if (engine != null && ready) try { engine.stop(); } catch (RuntimeException ignored) {}
    }

    private void releaseEngine() {
        ++initialization;
        ready = false;
        TextToSpeech old = engine;
        engine = null;
        if (old != null) try { old.shutdown(); } catch (RuntimeException ignored) {}
    }

    void close() {
        closed = true;
        stop();
        releaseEngine();
        ui.removeCallbacksAndMessages(null);
    }
}
