package com.puls.firstaid.rebuild;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class FallbackGuideCorpusTest {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    private static String decode(String encoded) {
        return new String(Base64.getDecoder().decode(encoded), StandardCharsets.UTF_8);
    }

    public static void main(String[] args) throws Exception {
        ArrayList<FallbackGuideIndex.Entry> entries=new ArrayList<>();
        ArrayList<FallbackGuideIndex.Phrase> phrases=new ArrayList<>();
        List<String> quickIds=new ArrayList<>();
        for (String line:Files.readAllLines(Path.of(args[0]),StandardCharsets.UTF_8)) {
            String[] c=line.split("\\t",-1);
            if ("G".equals(c[0])) {
                entries.add(new FallbackGuideIndex.Entry(c[1],decode(c[2]),decode(c[3]),decode(c[4]),c[5]));
            } else if ("P".equals(c[0])) {
                phrases.add(new FallbackGuideIndex.Phrase(decode(c[2]),Arrays.asList(c[1].split(","))));
            } else if ("Q".equals(c[0])) {
                quickIds.add(c[1]);
            } else throw new AssertionError("Unexpected corpus row");
        }
        check(entries.size()>=162,"Guide corpus shrank");
        check(phrases.size()>=194,"Phrase corpus shrank");
        FallbackGuideIndex idx=new FallbackGuideIndex(entries,phrases);
        check(quickIds.size()>=10,"Canonical quick links shrank");
        List<FallbackGuideIndex.Entry> browse=idx.find("");
        check(browse.size()==entries.size(),"All guides retained");
        Set<String> browseIds=new HashSet<>();
        int previousPriority=-1;
        for(int i=0;i<browse.size();i++) {
            FallbackGuideIndex.Entry entry=browse.get(i);
            check(browseIds.add(entry.id),"Duplicate browse guide");
            check(entry.priority>=previousPriority,"Browse urgency order");
            previousPriority=entry.priority;
            if(i<quickIds.size()) {
                check(entry.id.equals(quickIds.get(i)),"Quick browse order mismatch at "+i);
                check(entry.critical,"Only critical guides in quick browse");
            }
        }
        check(FallbackGuideIndex.page(browse,0).size()==24,"First page remains bounded");
        System.out.println("PASS: "+quickIds.size()+" canonical emergency shortcuts first; all remaining guides retained");
        int checked=0;
        for(FallbackGuideIndex.Phrase phrase:phrases) {
            List<FallbackGuideIndex.Entry> result=idx.find(phrase.normalized);
            Set<String> ids=new HashSet<>();
            for(FallbackGuideIndex.Entry entry:result) check(ids.add(entry.id),"Duplicate search result: "+entry.id);
            for(String id:phrase.ids) {
                check(ids.contains(id),"Missing canonical phrase target: "+phrase.normalized+" -> "+id);
                checked++;
            }
        }
        check(checked>=329,"Canonical phrase mappings shrank");
        check(idx.find("baby not breathing").get(0).id.equals("child-cpr"),"Specific infant/child phrase priority");
        check(idx.find("малыш подавился").get(0).id.equals("infant-choking"),"Specific infant choking phrase priority");
        check(idx.find("не дышет").stream().anyMatch(x->x.id.equals("cpr")),"Existing colloquial typo");
        check(idx.find("потеряла сознание").stream().anyMatch(x->x.id.equals("unconscious")),"Existing Russian phrase");
        check(idx.find("!!!").isEmpty(),"Punctuation-only query must not display unrelated results");
        check(idx.find("zznotfound123").isEmpty(),"Unmatched query must not display unrelated results");
        check(idx.find(" ").size()==entries.size(),"Blank browsing remains available");
        check(idx.find("CPR").stream().anyMatch(x->x.id.equals("cpr")),"Original exact search retained");
        System.out.println("PASS: "+entries.size()+" canonical guides, "+phrases.size()+" phrases, "+checked+" exact associations; urgency and specificity preserved");
    }
}
