package com.puls.firstaid.rebuild;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.IOException;
import java.util.Arrays;
import java.util.Random;

public final class MediaRangeStressTest {
    private static void check(boolean ok, String message) { if (!ok) throw new AssertionError(message); }
    private static void range(String h,long size,long start,long end) {
        MediaByteRange r=MediaByteRange.parse(h,size);
        check(r.start==start && r.end==end && r.length()==end-start+1 && r.partial,h);
    }
    public static void main(String[] args) throws Exception {
        String huge="999999999999999999999999999999999999";
        range("bytes=4-"+huge,100,4,99);
        range("bytes=-"+huge,100,0,99);
        range("bytes=000000000000000000000000000000000000000004-5",100,4,5);
        range("bytes=0-"+huge,Long.MAX_VALUE,0,Long.MAX_VALUE-1);
        try { MediaByteRange.parse("bytes="+huge+"-",100); throw new AssertionError("huge start accepted"); }
        catch(IllegalArgumentException expected) { }
        try { MediaByteRange.limit(new ByteArrayInputStream(new byte[0]),-1); throw new AssertionError("negative bound accepted"); }
        catch(IllegalArgumentException expected) { }
        byte[] data=new byte[4096]; Random rng=new Random(42); rng.nextBytes(data);
        for(int i=0;i<20000;i++) {
            int start=rng.nextInt(data.length), end=start+rng.nextInt(data.length-start);
            MediaByteRange r=MediaByteRange.parse("bytes="+start+"-"+end,data.length);
            InputStream src=new ByteArrayInputStream(data);
            MediaByteRange.skipFully(src,r.start);
            try(InputStream limited=MediaByteRange.limit(src,r.length())) {
                check(Arrays.equals(limited.readAllBytes(),Arrays.copyOfRange(data,start,end+1)),"range body mismatch");
                check(limited.read()==-1,"range leaked bytes");
            }
        }
        InputStream zeroBulk=new ByteArrayInputStream(data) {
            @Override public synchronized int read(byte[] b,int off,int len) { return 0; }
        };
        try(InputStream limited=MediaByteRange.limit(zeroBulk,16)) {
            byte[] buf=new byte[16];
            for(int i=0;i<16;i++)check(limited.read(buf,i,16-i)==1,"bulk read must make progress");
            check(Arrays.equals(buf,Arrays.copyOf(data,16)),"zero-progress fallback mismatch");
            check(limited.read()==-1,"zero-progress stream leaked bytes");
        }
        InputStream closed=MediaByteRange.limit(new ByteArrayInputStream(data),4);
        closed.close(); closed.close();
        try { closed.read(); throw new AssertionError("closed stream remained readable"); }
        catch(IOException expected) { }
        System.out.println("PASS: overflow-safe byte ranges, 20,000 randomized exact slices, zero-progress reads, negative bounds, closed streams");
    }
}
