package com.puls.firstaid.rebuild;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;

/** Deterministic local search: canonical phrase matches plus literal guide metadata. */
final class FallbackGuideIndex {
    static final int PAGE_SIZE = 24;
    private static final Pattern NON_WORD = Pattern.compile("[^\\p{L}\\p{N}]+");

    static final class Entry {
        final String id, ru, en, haystack, normalizedId, normalizedRu, normalizedEn;
        final boolean critical;
        final int priority;
        Entry(String id, String ru, String en, String aliases, boolean critical) {
            this(id, ru, en, aliases, critical ? "critical" : "common");
        }
        Entry(String id, String ru, String en, String aliases, String level) {
            this.id=id; this.ru=ru; this.en=en;
            this.priority="critical".equals(level)?0:"urgent".equals(level)?1:2;
            this.critical=priority==0;
            this.normalizedId=normalize(id); this.normalizedRu=normalize(ru); this.normalizedEn=normalize(en);
            this.haystack=normalize(id+" "+ru+" "+en+" "+aliases);
        }
        boolean exact(String q) {
            return q.equals(normalizedId)||q.equals(normalizedRu)||q.equals(normalizedEn);
        }
    }

    static final class Phrase {
        final String normalized;
        final String bounded;
        final int wordCount;
        final List<String> ids;

        Phrase(String text, List<String> ids) {
            normalized=normalize(text);
            if (normalized.isEmpty() || ids.isEmpty()) throw new IllegalArgumentException("Invalid phrase");
            bounded=" "+normalized+" ";
            wordCount=normalized.split(" ").length;
            this.ids=Collections.unmodifiableList(new ArrayList<>(ids));
        }
    }

    private final List<Entry> ordered;
    private final List<Phrase> phrases;

    FallbackGuideIndex(List<Entry> entries) {
        this(entries, Collections.emptyList());
    }

    FallbackGuideIndex(List<Entry> entries, List<Phrase> phrases) {
        ArrayList<Entry> rows=new ArrayList<>(entries.size());
        for (int priority=0;priority<3;priority++)
            for (Entry entry:entries) if (entry.priority==priority) rows.add(entry);
        ordered=Collections.unmodifiableList(rows);
        this.phrases=Collections.unmodifiableList(new ArrayList<>(phrases));
    }

    static String normalize(String text) {
        if (text==null) return "";
        String normalized=Normalizer.normalize(text, Normalizer.Form.NFC)
                .toLowerCase(Locale.ROOT).replace('ё','е');
        return NON_WORD.matcher(normalized).replaceAll(" ").trim();
    }

    private Map<String,Integer> phraseScores(String q) {
        if (phrases.isEmpty()) return Collections.emptyMap();
        String bounded=" "+q+" ";
        ArrayList<Phrase> hits=new ArrayList<>();
        for(Phrase phrase:phrases) if(bounded.contains(phrase.bounded)) hits.add(phrase);
        if(hits.isEmpty()) return Collections.emptyMap();
        Map<String,Integer> result=new HashMap<>();
        // Match whole phrases only. A more specific matching phrase takes precedence
        // over overlapping generic phrases, exactly as in the main interface.
        for(Phrase a:hits) {
            boolean generic=false;
            for(Phrase b:hits) {
                if(b.normalized.length()>a.normalized.length() && b.bounded.contains(a.bounded)) {
                    generic=true;
                    break;
                }
            }
            if(generic) continue;
            for(int i=0;i<a.ids.size();i++) {
                String id=a.ids.get(i);
                int score=10000+a.wordCount*1000-i*300;
                Integer previous=result.get(id);
                if(previous==null || score>previous) result.put(id,score);
            }
        }
        return result;
    }

    List<Entry> find(String query) {
        // Blank input is browsing; a nonblank input with no words is not a match.
        if(query==null || query.trim().isEmpty()) return ordered;
        String q=normalize(query);
        if(q.isEmpty()) return Collections.emptyList();
        String[] terms=q.split(" ");
        Map<String,Integer> scores=phraseScores(q);
        ArrayList<Entry> result=new ArrayList<>();
        List<List<Entry>> ranked=new ArrayList<>(6);
        for(int i=0;i<6;i++) ranked.add(new ArrayList<>());
        for(Entry entry:ordered) {
            boolean matches=scores.containsKey(entry.id);
            if(!matches) {
                matches=true;
                for(String term:terms) if(!entry.haystack.contains(term)) { matches=false; break; }
            }
            if(matches) ranked.get(entry.priority*2+(entry.exact(q)?0:1)).add(entry);
        }
        // Preserve urgency, exact-title ordering and stable source order; within
        // equal groups prefer the already-curated phrase targets.
        for(List<Entry> bucket:ranked) {
            if(!scores.isEmpty() && bucket.size()>1)
                bucket.sort((a,b)->Integer.compare(scores.getOrDefault(b.id,0),scores.getOrDefault(a.id,0)));
            result.addAll(bucket);
        }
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
