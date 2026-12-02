package com.puls.firstaid.rebuild;

/** Validates the exact same emergency number format accepted by the main UI. */
final class EmergencySettings {
    private EmergencySettings() {}
    static boolean validNumber(String value) {
        return value != null && value.matches("\\+?[0-9]{2,7}");
    }
    static String safeNumber(String value) {
        return validNumber(value) ? value : "112";
    }
    static boolean validLanguage(String value) {
        return "ru".equals(value) || "en".equals(value);
    }
}
