package com.puls.firstaid.rebuild;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/** Pure Java search, shared by the native fallback UI and JVM regression tests. */
final class FallbackGuideIndex {
    static final int PAGE_SIZE = 24;
    private static final Pattern SEPARATORS = Pattern.compile("[^\\p{L}\\p{N}]+");
    static final class Entry {
        final String id, ru, en, haystack, normalizedId, normalizedRu, normalizedEn;
        final boolean critical;
        final int priority;
        Entry(String id, String ru, String en, String aliases, boolean critical) {
            this(id,ru,en,aliases,critical?"critical":"common");
        }
        Entry(String id, String ru, String en, String aliases, String level) {
            this.id=id; this.ru=ru; this.en=en;
            this.priority="critical".equals(level)?0:"urgent".equals(level)?1:2;
            this.critical=priority==0;
            this.normalizedId=normalize(id); this.normalizedRu=normalize(ru); this.normalizedEn=normalize(en);
            this.haystack=normalize(id+" "+ru+" "+en+" "+aliases);
        }
    }

    private final List<Entry> ordered;
    FallbackGuideIndex(List<Entry> entries) {
        ArrayList<Entry> rows=new ArrayList<>(entries.size());
        for (int priority=0;priority<3;priority++)
            for (Entry entry:entries) if (entry.priority==priority) rows.add(entry);
        ordered=Collections.unmodifiableList(rows);
    }

    static String normalize(String text) {
        return SEPARATORS.matcher(Normalizer.normalize(text, Normalizer.Form.NFC)
                .toLowerCase(Locale.ROOT).replace('ё','е')).replaceAll(" ").trim();
    }

    /** Normalized words are separated by a single space. No new matches are inferred. */
    private static boolean wholeWord(String text, String term, int start) {
        for (int pos=start; pos>=0; pos=text.indexOf(term,pos+1)) {
            int end=pos+term.length();
            if ((pos==0 || text.charAt(pos-1)==' ') &&
                    (end==text.length() || text.charAt(end)==' ')) return true;
        }
        return false;
    }

    List<Entry> find(String query) {
        String q=normalize(query);
        if(q.isEmpty()) return ordered;
        String[] terms=q.split(" ");
        ArrayList<Entry> result=new ArrayList<>();
        List<List<Entry>> ranked=new ArrayList<>(9);
        for(int i=0;i<9;i++) ranked.add(new ArrayList<>());
        for(Entry entry:ordered) {
            boolean matches=true, whole=true;
            for(String term:terms) {
                int first=entry.haystack.indexOf(term);
                if(first<0) { matches=false; break; }
                if(whole && !wholeWord(entry.haystack,term,first)) whole=false;
            }
            if(matches) {
                boolean title=q.equals(entry.normalizedId)||q.equals(entry.normalizedRu)||q.equals(entry.normalizedEn);
                ranked.get(entry.priority*3+(title?0:whole?1:2)).add(entry);
            }
        }
        for(List<Entry> bucket:ranked) result.addAll(bucket);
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
