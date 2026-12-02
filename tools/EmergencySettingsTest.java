package com.puls.firstaid.rebuild;

public final class EmergencySettingsTest {
    private static void check(boolean ok, String label) {
        if (!ok) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        int count=0;
        for(String number:new String[]{"112","911","999","15","000","+1234567","1234567"}) {
            check(EmergencySettings.validNumber(number),"valid format: "+number);
            check(number.equals(EmergencySettings.safeNumber(number)),"preserve configured number");
            count+=2;
        }
        for(String number:new String[]{null,"","1","+","112 "," 112","112\n","1-12","tel:112","112#","112,911","12345678","１２３","+1","++112"}) {
            check(!EmergencySettings.validNumber(number),"invalid format: "+number);
            check("112".equals(EmergencySettings.safeNumber(number)),"default for invalid input");
            count+=2;
        }
        for(String lang:new String[]{"ru","en"}) { check(EmergencySettings.validLanguage(lang),"valid language"); count++; }
        for(String lang:new String[]{null,"","RU","en-US","de","ru\n"}) { check(!EmergencySettings.validLanguage(lang),"invalid language"); count++; }
        System.out.println("PASS: "+count+" emergency preference assertions (format only, not service verification)");
    }
}
