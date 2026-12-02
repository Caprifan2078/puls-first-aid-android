package com.puls.firstaid.rebuild;

public final class GuideSpeechCommandTest {
    private static void check(boolean ok, String label) {
        if (!ok) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        GuideSpeechCommand command=GuideSpeechCommand.parse("speech:ru:cpr:0","/topic/cpr","ru");
        check(command!=null && command.index==0 && "cpr".equals(command.topic),"valid Russian step");
        command=GuideSpeechCommand.parse("speech:en:child-cpr:4","/topic/child-cpr","en");
        check(command!=null && command.index==4 && "en".equals(command.language),"valid English step");
        check(command.validIndex(5),"last valid step");
        check(!command.validIndex(4),"out of range");
        check(!command.validIndex(0),"empty guide");
        String[] invalid={null,"","speech:stop","speech:ru:cpr:-1","speech:ru:cpr:1000","speech:ru:cpr:1.0","speech:ru:cpr:1\n","speech:ru:cpr:1:extra","speech:ru:cpr:0 arbitrary text","speech:ru:../cpr:0","speech:ru:CPr:0","speech:de:cpr:0","speech:ru:cpr:+1","speech:ru:"+ "a".repeat(150)+":0"};
        for(String value:invalid) check(GuideSpeechCommand.parse(value,"/topic/cpr","ru")==null,"reject "+value);
        for(String route:new String[]{null,"","/sos","/topic/burn","/topic/cpr/","/topic/cpr?x","/topic/%63pr"}) check(GuideSpeechCommand.parse("speech:ru:cpr:0",route,"ru")==null,"reject stale route "+route);
        for(String language:new String[]{null,"en","de","RU"}) check(GuideSpeechCommand.parse("speech:ru:cpr:0","/topic/cpr",language)==null,"reject stale language "+language);
        System.out.println("PASS: "+(5+invalid.length+7+4)+" canonical speech command checks");
    }
}
