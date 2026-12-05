package com.puls.firstaid.rebuild;

/** Allowlisted local fragments for Activity restoration. No external URL handling. */
final class AppRoute {
    private AppRoute() {}
    static boolean isAllowed(String hash) {
        return hash != null && hash.length() <= 160
            && hash.matches("/(?:home|sos|more(?:/study(?:/[a-z0-9-]+)?)?|favorites|review(?:/(?:guide|medicine)/[a-z0-9-]+)?|kits(?:/medicines)?|catalog(?:/[a-z0-9-]+)?|topic/[a-z0-9-]+)");
    }
}
