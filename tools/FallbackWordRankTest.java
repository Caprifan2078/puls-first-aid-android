package com.puls.firstaid.rebuild;
import java.util.*;
public final class FallbackWordRankTest {
    static void expect(boolean b, String msg) { if (!b) throw new AssertionError(msg); }
    static List<String> ids(List<FallbackGuideIndex.Entry> entries) {
        ArrayList<String> out=new ArrayList<>(); for(var e:entries) out.add(e.id); return out;
    }
    public static void main(String[] args) {
        var rows=List.of(
            new FallbackGuideIndex.Entry("a","Изжога","Heartburn","ожоговый", "common"),
            new FallbackGuideIndex.Entry("b","Тепловая травма","Heat injury","burn ожог", "common"),
            new FallbackGuideIndex.Entry("c","Ожог","Burn","горячая вода", "common"),
            new FallbackGuideIndex.Entry("d","Срочная тема","Burning eyes","ожоговый", "urgent"),
            new FallbackGuideIndex.Entry("e","Тема","Emergency","burn ожог", "critical"));
        var idx=new FallbackGuideIndex(rows);
        expect(ids(idx.find("burn")).equals(List.of("e","d","c","b","a")),"urgency, exact title, complete token, partial token");
        expect(ids(idx.find("ОЖОГ!")).equals(List.of("e","d","c","b","a")),"Cyrillic and punctuation");
        expect(ids(idx.find("burn heat")).equals(List.of("b")),"unordered multi-term match");
        expect(ids(idx.find("burn burn")).equals(List.of("e","d","b","c","a")),"repeated query terms retain results");
        expect(idx.find("zzz not found").isEmpty(),"no invented matches");
        expect(idx.find(" ").size()==5,"empty query lists all");
        Random random=new Random(42);
        var corpus=new ArrayList<FallbackGuideIndex.Entry>();
        for(int i=0;i<10000;i++) corpus.add(new FallbackGuideIndex.Entry("g"+i,"Тема "+i,"Guide "+i,i%3==0?"whole word":"wordpart",i%5==0?"critical":i%5==1?"urgent":"common"));
        var stress=new FallbackGuideIndex(corpus);
        long start=System.nanoTime();
        for(int i=0;i<300;i++) {
            String q=i%2==0?"word":"guide "+random.nextInt(10000);
            var actual=stress.find(q); Set<String> expected=new HashSet<>();
            for(var e:corpus){boolean ok=true; for(String t:q.split(" ")) if(!e.haystack.contains(t))ok=false; if(ok)expected.add(e.id);}
            expect(expected.equals(new HashSet<>(ids(actual))),"matching set changed: "+q);
            int last=-1;
            for(var e:actual){expect(e.priority>=last,"urgency inversion");last=e.priority;}
        }
        System.out.printf("PASS: bilingual ranking, no lost matches, 10,000 rows x 300 queries (%.1f ms incl. reference checks)%n",(System.nanoTime()-start)/1e6);
    }
}
