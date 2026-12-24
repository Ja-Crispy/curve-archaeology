// JavaRandomRef.java -- reference vectors from the installed JDK for
// java.util.Random, nextBytes, nextInt(bound), nextLong, nextDouble and
// BigInteger(numBits, rnd). Prints JSON. Build/run: see gens/ref/build.sh.
import java.math.BigInteger;
import java.util.Random;

public class JavaRandomRef {
    static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder();
        for (byte x : b) sb.append(String.format("%02x", x));
        return sb.toString();
    }
    public static void main(String[] a) {
        long[] seeds = {0L, 1L, 42L, 863711343L, -1L, 0x5DEECE66DL, 1234567890123L};
        System.out.println("{\"_provenance\": {\"source\": \"java.util.Random / java.math.BigInteger, " + System.getProperty("java.vm.name") + " " + System.getProperty("java.version") + " via gens/ref/JavaRandomRef.java\", \"kind\": \"reference runtime\"},");
        System.out.println("\"seeds\": [");
        for (int s = 0; s < seeds.length; s++) {
            long seed = seeds[s];
            StringBuilder sb = new StringBuilder();
            sb.append("  {\"seed\": ").append(seed);
            Random r = new Random(seed);
            sb.append(", \"nextInt\": [");
            for (int i = 0; i < 6; i++) sb.append(i > 0 ? ", " : "").append(r.nextInt());
            r = new Random(seed);
            sb.append("], \"nextLong\": [");
            for (int i = 0; i < 4; i++) sb.append(i > 0 ? ", " : "").append(r.nextLong());
            r = new Random(seed);
            sb.append("], \"nextDouble_bits\": [");
            for (int i = 0; i < 3; i++) sb.append(i > 0 ? ", " : "").append(Double.doubleToLongBits(r.nextDouble()));
            r = new Random(seed);
            byte[] bytes = new byte[11];
            r.nextBytes(bytes);
            sb.append("], \"nextBytes11\": \"").append(hex(bytes)).append("\"");
            r = new Random(seed);
            sb.append(", \"nextInt_bound_100\": [");
            for (int i = 0; i < 8; i++) sb.append(i > 0 ? ", " : "").append(r.nextInt(100));
            r = new Random(seed);
            sb.append("], \"nextInt_bound_1024\": [");
            for (int i = 0; i < 4; i++) sb.append(i > 0 ? ", " : "").append(r.nextInt(1024));
            r = new Random(seed);
            sb.append("], \"nextInt_bound_7\": [");
            for (int i = 0; i < 8; i++) sb.append(i > 0 ? ", " : "").append(r.nextInt(7));
            sb.append("]");
            int[] bitsList = {1, 7, 8, 9, 31, 32, 33, 160, 163, 192, 256, 521};
            sb.append(", \"biginteger_numBits\": [");
            for (int k = 0; k < bitsList.length; k++) {
                r = new Random(seed);
                BigInteger b = new BigInteger(bitsList[k], r);
                sb.append(k > 0 ? ", " : "").append("[").append(bitsList[k]).append(", \"").append(b.toString(16)).append("\"]");
            }
            sb.append("]");
            // consecutive BigIntegers from one stream
            r = new Random(seed);
            sb.append(", \"biginteger_192_x3\": [");
            for (int k = 0; k < 3; k++) sb.append(k > 0 ? ", " : "").append("\"").append(new BigInteger(192, r).toString(16)).append("\"");
            sb.append("]}").append(s + 1 < seeds.length ? "," : "");
            System.out.println(sb);
        }
        System.out.println("]}");
    }
}
