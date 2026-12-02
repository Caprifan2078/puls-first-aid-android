package com.puls.firstaid.rebuild;

public final class GuideSpeechPolicyTest {
    private static void check(boolean value, String name) {
        if (!value) throw new AssertionError(name);
    }
    public static void main(String[] args) {
        int count=0;
        for (String request : new String[]{"ru","en","de",null})
            for (String actual : new String[]{"ru","en","de",null})
                for (boolean network : new boolean[]{true,false})
                    for (boolean missing : new boolean[]{true,false}) {
                        boolean expected = ("ru".equals(request)||"en".equals(request))
                            && java.util.Objects.equals(request,actual) && !network && !missing;
                        check(GuideSpeechPolicy.accepts(request,actual,network,missing)==expected,"voice policy");
                        count++;
                    }
        check(!GuideSpeechPolicy.validText(null,10),"null");
        check(!GuideSpeechPolicy.validText("",10),"empty");
        check(!GuideSpeechPolicy.validText("   ",10),"blank");
        check(GuideSpeechPolicy.validText("Шаг",3),"exact limit");
        check(!GuideSpeechPolicy.validText("Шаг",2),"oversize");
        check(GuideSpeechPolicy.validText("Step",10),"English");
        System.out.println("PASS: "+(count+6)+" speech policy assertions");
    }
}
