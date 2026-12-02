package com.puls.firstaid.rebuild;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Pure Java search, shared by the native fallback UI and JVM regression tests. */
final class FallbackGuideIndex {
    static final int PAGE_SIZE = 24;
    static final class Entry {
        final String id, ru, en, haystack, normalizedId, normalizedRu, normalizedEn;
        final boolean critical;
        Entry(String id, String ru, String en, String aliases, boolean critical) {
            this.id=id; this.ru=ru; this.en=en; this.critical=critical;
            this.normalizedId=normalize(id); this.normalizedRu=normalize(ru); this.normalizedEn=normalize(en);
            this.haystack=normalize(id+" "+ru+" "+en+" "+aliases);
        }
    }

    private final List<Entry> ordered;
    FallbackGuideIndex(List<Entry> entries) {
        ArrayList<Entry> rows=new ArrayList<>(entries.size());
        for (Entry entry:entries) if (entry.critical) rows.add(entry);
        for (Entry entry:entries) if (!entry.critical) rows.add(entry);
        ordered=Collections.unmodifiableList(rows);
    }

    static String normalize(String text) {
        return Normalizer.normalize(text, Normalizer.Form.NFC).toLowerCase(Locale.ROOT).replace('ё','е')
                .replaceAll("[^\\p{L}\\p{N}]+"," ").trim();
    }

    List<Entry> find(String query) {
        String q=normalize(query);
        if(q.isEmpty()) return ordered;
        String[] terms=q.split(" ");
        ArrayList<Entry> result=new ArrayList<>();
        ArrayList<Entry> criticalExact=new ArrayList<>(), criticalOther=new ArrayList<>(), exact=new ArrayList<>(), other=new ArrayList<>();
        for(Entry entry:ordered) {
            boolean matches=true;
            for(String term:terms) if(!entry.haystack.contains(term)) { matches=false; break; }
            if(matches) {
                boolean title=q.equals(entry.normalizedId)||q.equals(entry.normalizedRu)||q.equals(entry.normalizedEn);
                (entry.critical ? (title ? criticalExact : criticalOther) : (title ? exact : other)).add(entry);
            }
        }
        result.addAll(criticalExact); result.addAll(criticalOther); result.addAll(exact); result.addAll(other);
        return result;
    }

    static int pageCount(int count) {
        return count<=0 ? 1 : 1+(count-1)/PAGE_SIZE;
    }

    static int clampPage(int page, int count) {
        return Math.max(0, Math.min(page,pageCount(count)-1));
    }

    static List<Entry> page(List<Entry> entries, int requestedPage) {
        int start=clampPage(requestedPage,entries.size())*PAGE_SIZE;
        return entries.subList(start,Math.min(entries.size(),start+PAGE_SIZE));
    }
}
