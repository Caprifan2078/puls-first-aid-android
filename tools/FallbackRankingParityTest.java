package com.puls.firstaid.rebuild;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Random;
import java.util.Set;

public final class FallbackRankingParityTest {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    private static List<String> ids(List<FallbackGuideIndex.Entry> entries) {
        List<String> result = new ArrayList<>();
        for (FallbackGuideIndex.Entry e : entries) result.add(e.id);
        return result;
    }
    private static FallbackGuideIndex.Entry row(String id, String ru, String en, String aliases, String urgency) {
        return new FallbackGuideIndex.Entry(id, ru, en, aliases, urgency);
    }
    public static void main(String[] args) {
        List<FallbackGuideIndex.Entry> rows = List.of(
            row("partial", "Изжога", "Heartburn", "ожоговый", "common"),
            row("whole", "Тепловая травма", "Heat injury", "burn ожог", "common"),
            row("exact", "Ожог", "Burn", "", "common"),
            row("curated", "Особая тема", "Special topic", "", "common"),
            row("critical", "Критическая", "Emergency", "burning ожоговый", "critical"),
            row("specific", "Уточнение", "Specific topic", "", "common"));
        FallbackGuideIndex plain = new FallbackGuideIndex(rows);
        List<String> expected = List.of("critical", "exact", "whole", "partial");
        check(ids(plain.find("burn")).equals(expected), "whole word must precede substring");
        check(ids(plain.find("ОЖОГ! ")).equals(expected), "Russian whole-word priority");
        FallbackGuideIndex curated = new FallbackGuideIndex(rows, List.of(
            new FallbackGuideIndex.Phrase("burn", List.of("curated")),
            new FallbackGuideIndex.Phrase("special burn", List.of("specific"))));
        check(ids(curated.find("burn")).equals(List.of("critical", "exact", "curated", "whole", "partial")), "urgency, exact, curated, whole, substring");
        check(ids(curated.find("special burn")).equals(List.of("specific")), "specific curated phrase suppresses generic phrase");
        check(curated.find("!!!").isEmpty(), "punctuation is not browsing");
        check(curated.find(" ").size() == rows.size(), "blank is browsing");
        check(curated.find("zzznotfound").isEmpty(), "no fabricated matches");
        ArrayList<FallbackGuideIndex.Entry> large = new ArrayList<>();
        for (int i=0; i<10000; i++) large.add(row("g"+i, "Тема "+i, "Guide "+i,
            i%3==0 ? "whole word" : "wordpart", i%5==0 ? "critical" : i%5==1 ? "urgent" : "common"));
        FallbackGuideIndex stress = new FallbackGuideIndex(large);
        Random random = new Random(42);
        long start = System.nanoTime();
        for (int i=0; i<300; i++) {
            String q = i%2==0 ? "word" : "guide "+random.nextInt(10000);
            List<FallbackGuideIndex.Entry> actual = stress.find(q);
            Set<String> reference = new HashSet<>();
            for (FallbackGuideIndex.Entry e : large) {
                boolean hit = true;
                for (String term : q.split(" ")) if (!e.haystack.contains(term)) { hit=false; break; }
                if (hit) reference.add(e.id);
            }
            check(reference.equals(new HashSet<>(ids(actual))) && actual.size()==reference.size(), "recall changed: "+q);
            int last=-1;
            for (FallbackGuideIndex.Entry e : actual) {
                check(e.priority>=last, "urgency inversion"); last=e.priority;
            }
        }
        System.out.printf("PASS: bilingual whole-word ranking with curated phrase priority; 10,000 rows x 300 queries (%.1f ms with reference checks)%n", (System.nanoTime()-start)/1e6);
    }
}
