package com.puls.firstaid.rebuild;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Only references to canonical guide steps, never arbitrary text from WebView. */
final class GuideSpeechCommand {
    private static final Pattern COMMAND = Pattern.compile("speech:(ru|en):([a-z0-9-]{1,140}):([0-9]{1,3})");
    final String language, topic;
    final int index;

    private GuideSpeechCommand(String language, String topic, int index) {
        this.language=language; this.topic=topic; this.index=index;
    }

    static GuideSpeechCommand parse(String message, String currentRoute, String currentLanguage) {
        if (message==null || message.length()>160) return null;
        Matcher m=COMMAND.matcher(message);
        if (!m.matches() || !("/topic/"+m.group(2)).equals(currentRoute) ||
                !m.group(1).equals(currentLanguage)) return null;
        return new GuideSpeechCommand(m.group(1),m.group(2),Integer.parseInt(m.group(3)));
    }

    boolean validIndex(int count) {
        return index>=0 && index<count;
    }
}
