package com.puls.firstaid.rebuild;

/** Pure policy: never select an online, missing, or wrong-language voice. */
final class GuideSpeechPolicy {
    private GuideSpeechPolicy() {}
    static boolean accepts(String requested, String actual, boolean network, boolean missing) {
        return ("ru".equals(requested) || "en".equals(requested))
                && requested.equals(actual) && !network && !missing;
    }
    static boolean validText(String text, int limit) {
        return text != null && !text.trim().isEmpty() && text.length() <= limit;
    }
}
