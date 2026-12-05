package com.puls.firstaid.rebuild;

public final class AppRouteTest {
    public static void main(String[] args) {
        for (String hash : new String[]{"/home","/sos","/more","/more/study","/more/study/cpr","/more/study/chemical-eye","/kits/medicines","/catalog/injuries","/topic/cpr","/review","/review/guide/cpr","/review/medicine/paracetamol","/favorites"}) {
            if (!AppRoute.isAllowed(hash)) throw new AssertionError("Rejected local route: " + hash);
        }
        for (String hash : new String[]{null,"","/more/study/","/more/study/cpr/extra","/more/study/../sos","/more/study/%2f","/review/guide/","/review/guide/../sos","/review/medicine/../sos","/review/medicine/","/review/medicine/%2f","//evil.example","https://evil.example","/more/study/CPR","/more/study/"+"a".repeat(161)}) {
            if (AppRoute.isAllowed(hash)) throw new AssertionError("Accepted invalid route: " + hash);
        }
        System.out.println("PASS: 28 local route restoration cases");
    }
}
