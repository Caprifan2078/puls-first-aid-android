package com.puls.firstaid.rebuild;

import java.io.EOFException;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Objects;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Single HTTP byte range; independent of Android for host-side tests. */
final class MediaByteRange {
    private static final Pattern RANGE = Pattern.compile("bytes=(\\d*)-(\\d*)", Pattern.CASE_INSENSITIVE);
    final long start, end;
    final boolean partial;

    private MediaByteRange(long start, long end, boolean partial) {
        this.start = start;
        this.end = end;
        this.partial = partial;
    }

    long length() { return end - start + 1; }

    /** RFC 9110 byte ranges can contain numerals larger than a signed long.
     * Saturation is safe: starts at MAX are unsatisfiable, ends/suffixes clamp.
     */
    private static long decimal(String digits) {
        if (digits.isEmpty()) throw new IllegalArgumentException("Empty range number");
        long value = 0;
        for (int i=0; i<digits.length(); i++) {
            int digit = digits.charAt(i)-'0';
            if (value > (Long.MAX_VALUE-digit)/10) return Long.MAX_VALUE;
            value = value*10+digit;
        }
        return value;
    }

    static MediaByteRange parse(String header, long size) {
        if (size <= 0) throw new IllegalArgumentException("Empty media");
        if (header == null) return new MediaByteRange(0, size - 1, false);
        if (header.length() > 100) throw new IllegalArgumentException("Invalid range");
        Matcher matcher = RANGE.matcher(header.trim());
        if (!matcher.matches()) throw new IllegalArgumentException("Invalid or multiple ranges");
        String first = matcher.group(1), last = matcher.group(2);
        if (first.isEmpty()) {
            long suffix = decimal(last);
            if (suffix <= 0) throw new IllegalArgumentException("Empty suffix");
            return new MediaByteRange(Math.max(0, size - suffix), size - 1, true);
        }
        long start = decimal(first);
        long end = last.isEmpty() ? size - 1 : Math.min(decimal(last), size - 1);
        if (start >= size || end < start) throw new IllegalArgumentException("Unsatisfiable range");
        return new MediaByteRange(start, end, true);
    }

    static void skipFully(InputStream input, long bytes) throws IOException {
        Objects.requireNonNull(input);
        if (bytes < 0) throw new IllegalArgumentException("Negative offset");
        while (bytes > 0) {
            long skipped = input.skip(bytes);
            if (skipped > 0) bytes -= skipped;
            else {
                if (input.read() == -1) throw new EOFException("Media shorter than expected");
                bytes--;
            }
        }
    }

    /**
     * Android WebView may apply its HTTP Range to the returned stream again.
     * The descriptor has already been positioned at the requested offset.
     * Advertise a virtual, skip-only prefix so Chromium's second seek cannot
     * discard the requested bytes. If a reader consumes the HTTP body directly,
     * it sees only the real bounded bytes, never padding or pre-range data.
     */
    InputStream webViewBody(InputStream input) throws IOException {
        skipFully(input, start);
        InputStream body = limit(input, length());
        if (!partial || start == 0) return body;
        return new FilterInputStream(body) {
            private long prefix = start;
            private boolean closed;
            private void ensureOpen() throws IOException {
                if (closed) throw new IOException("Closed media stream");
            }
            @Override public int available() throws IOException {
                ensureOpen();
                int remaining = in.available();
                return prefix >= Integer.MAX_VALUE - (long)remaining
                        ? Integer.MAX_VALUE : (int)(prefix + remaining);
            }
            @Override public long skip(long n) throws IOException {
                ensureOpen();
                if (n <= 0) return 0;
                long virtual = Math.min(prefix, n);
                prefix -= virtual;
                return virtual + (n > virtual ? in.skip(n - virtual) : 0);
            }
            @Override public int read() throws IOException {
                ensureOpen();
                prefix = 0;
                return in.read();
            }
            @Override public int read(byte[] b, int off, int len) throws IOException {
                Objects.requireNonNull(b);
                ensureOpen();
                if (off < 0 || len < 0 || off > b.length - len) throw new IndexOutOfBoundsException();
                if (len == 0) return 0;
                prefix = 0;
                return in.read(b, off, len);
            }
            @Override public boolean markSupported() { return false; }
            @Override public synchronized void mark(int limit) { }
            @Override public synchronized void reset() throws IOException { throw new IOException("mark/reset unsupported"); }
            @Override public synchronized void close() throws IOException {
                if (!closed) {
                    closed = true;
                    super.close();
                }
            }
        };
    }

    static InputStream limit(InputStream input, long count) {
        Objects.requireNonNull(input);
        if (count < 0) throw new IllegalArgumentException("Negative range length");
        return new FilterInputStream(input) {
            private long remaining = count;
            private volatile boolean closed;
            private void ensureOpen() throws IOException {
                if (closed) throw new IOException("Closed media stream");
            }
            @Override public synchronized void close() throws IOException {
                if (!closed) {
                    closed = true;
                    super.close();
                }
            }
            @Override public int read() throws IOException {
                ensureOpen();
                if (remaining == 0) return -1;
                int value = in.read();
                if (value == -1) throw new EOFException("Truncated media");
                remaining--;
                return value;
            }
            @Override public int read(byte[] bytes, int offset, int length) throws IOException {
                Objects.requireNonNull(bytes);
                ensureOpen();
                if (offset < 0 || length < 0 || offset > bytes.length - length)
                    throw new IndexOutOfBoundsException();
                if (length == 0) return 0;
                if (remaining == 0) return -1;
                int read = in.read(bytes, offset, (int)Math.min(length, remaining));
                if (read == -1) throw new EOFException("Truncated media");
                if (read == 0) {
                    // Defend against non-progressing bulk streams without spinning.
                    bytes[offset] = (byte) read();
                    return 1;
                }
                remaining -= read;
                return read;
            }
            @Override public long skip(long n) throws IOException {
                ensureOpen();
                if (n <= 0 || remaining == 0) return 0;
                long skipped = in.skip(Math.min(n, remaining));
                remaining -= skipped;
                return skipped;
            }
            @Override public int available() throws IOException {
                ensureOpen();
                return (int)Math.min(in.available(), remaining);
            }
            @Override public boolean markSupported() { return false; }
            @Override public synchronized void mark(int limit) { }
            @Override public synchronized void reset() throws IOException { throw new IOException("mark/reset unsupported"); }
        };
    }
}
