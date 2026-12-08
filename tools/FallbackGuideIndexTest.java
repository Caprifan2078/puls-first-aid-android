package com.puls.firstaid.rebuild;
import java.util.ArrayList;
import java.util.List;

public final class FallbackGuideIndexTest {
    private static void check(boolean value, String message) { if (!value) throw new AssertionError(message); }
    public static void main(String[] args) {
        ArrayList<FallbackGuideIndex.Entry> entries=new ArrayList<>();
        entries.add(new FallbackGuideIndex.Entry("burn","Ожог","Burn","горячая вода",false));
        entries.add(new FallbackGuideIndex.Entry("child","Ребёнок не дышит","Child not breathing","младенец",true));
        entries.add(new FallbackGuideIndex.Entry("other","Другая тема","Other","",false));
        FallbackGuideIndex idx=new FallbackGuideIndex(entries);
        check(idx.find("").size()==3,"all");
        check(idx.find("").get(0).id.equals("child"),"critical first");
        check(idx.find("РЕБЕНОК,  ДЫШИТ").size()==1,"Russian normalization");
        check(idx.find("breathing child").size()==1,"English multiword");
        check(idx.find("младенец").size()==1,"aliases");
        check(idx.find("unknown xyz").isEmpty(),"empty");
        check(idx.find("burn"+" ".repeat(508)).size()==1,"512 chars accepted");
        check(idx.find("burn"+" ".repeat(509)).isEmpty(),"513 chars rejected without truncation");
        check(idx.find(" ".repeat(100000)).isEmpty(),"oversized whitespace is not browse");
        check(idx.find("горячая вода").get(0).id.equals("burn"),"multiword alias");
        check(FallbackGuideIndex.page(idx.find(""),99).size()==3,"clamp");
        check(FallbackGuideIndex.page(idx.find("missing"),-1).isEmpty(),"empty page");
        entries.clear();
        entries.add(new FallbackGuideIndex.Entry("other","Другая тема","Heartburn","ожог",false));
        entries.add(new FallbackGuideIndex.Entry("burn","Ожог","Burn","горячая вода",false));
        entries.add(new FallbackGuideIndex.Entry("cpr","Реанимация","Resuscitation","",true));
        entries.add(new FallbackGuideIndex.Entry("child","Ребёнок","Child","",true));
        idx=new FallbackGuideIndex(entries);
        check(idx.find("burn").get(0).id.equals("burn"),"exact title within severity");
        check(idx.find("cpr").size()==1,"identifier lookup");
        check(idx.find("Ребе\u0308нок").size()==1,"decomposed Cyrillic");
        check(idx.find("").get(0).critical,"critical first");
        check(idx.find("unknown").isEmpty(),"no unrelated results");
        entries.clear();
        entries.add(new FallbackGuideIndex.Entry("common","Обычная","Burn","shared","common"));
        entries.add(new FallbackGuideIndex.Entry("urgent-other","Срочная","Urgent burn","shared","urgent"));
        entries.add(new FallbackGuideIndex.Entry("urgent-exact","Срочная точная","Burn","shared","urgent"));
        entries.add(new FallbackGuideIndex.Entry("critical","Критическая","Critical burn","shared","critical"));
        idx=new FallbackGuideIndex(entries);
        check(idx.find("").get(0).id.equals("critical"),"critical before urgent");
        check(idx.find("").get(1).id.equals("urgent-other"),"urgent before common");
        check(idx.find("burn").get(0).id.equals("critical"),"urgency before exact title");
        check(idx.find("burn").get(1).id.equals("urgent-exact"),"exact title within urgent");
        check(idx.find("burn").get(3).id.equals("common"),"common last");
        check(idx.find("shared").size()==4,"all urgency levels retained");
        entries.clear();
        for(int i=0;i<10000;i++)entries.add(new FallbackGuideIndex.Entry("g"+i,"Тема "+i,"Guide "+i,"общий",i%2==0));
        idx=new FallbackGuideIndex(entries);
        long start=System.nanoTime();
        int hits=0;
        for(int i=0;i<300;i++)hits+=idx.find("guide "+i).size();
        long elapsed=System.nanoTime()-start;
        List<FallbackGuideIndex.Entry> all=idx.find("");
        check(all.size()==10000,"all 10000");
        check(FallbackGuideIndex.pageCount(all.size())==417,"page count");
        check(FallbackGuideIndex.page(all,0).size()==24,"bounded first page");
        check(FallbackGuideIndex.page(all,416).size()==16,"last page");
        check(FallbackGuideIndex.page(all,9999).size()==16,"bounded invalid page");
        check(FallbackGuideIndex.page(all,-99).get(0).id.equals("g0"),"negative page");
        check(idx.find("общий").size()==10000,"all aliases");
        check(hits>0,"queries executed");
        System.out.println("PASS: native search normalization, ordering, pagination; 10000 entries, 300 queries in "+(elapsed/1000000.0)+" ms");
    }
}
