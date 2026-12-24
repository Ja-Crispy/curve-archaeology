import java.io.IOException;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.*;
import java.util.concurrent.TimeUnit;

import static java.nio.charset.StandardCharsets.UTF_8;

public class Interop {
    record Suite(String group, String javaName, String digest, String otherDigest) {}
    static final List<Suite> SUITES = List.of(
        new Suite("prime256v1", "secp256r1", "SHA256", "SHA384"),
        new Suite("secp384r1", "secp384r1", "SHA384", "SHA512"),
        new Suite("secp521r1", "secp521r1", "SHA512", "SHA256")
    );
    static final String PROVIDER = "SunEC";
    final Path dir;

    Interop(Path dir) { this.dir = dir; }

    record Result(int status, String output, String errors) {}

    Result openssl(String... args) throws Exception {
        var command = new ArrayList<>(List.of("openssl"));
        command.addAll(Arrays.asList(args));
        Path out = dir.resolve("stdout"), err = dir.resolve("stderr");
        var builder = new ProcessBuilder(command).directory(dir.toFile())
            .redirectOutput(out.toFile()).redirectError(err.toFile());
        builder.environment().put("LC_ALL", "C");
        Process p = builder.start();
        p.getOutputStream().close();
        if (!p.waitFor(10, TimeUnit.SECONDS)) {
            p.destroyForcibly().waitFor();
            throw new IOException("OpenSSL timed out during " + args[0]);
        }
        return new Result(p.exitValue(), Files.readString(out).strip(), Files.readString(err).strip());
    }

    String requireSuccess(String... args) throws Exception {
        Result r = openssl(args);
        if (r.status != 0) throw new IOException("OpenSSL " + args[0] + " failed: " + r.errors);
        return r.output;
    }

    KeyPair sunKey(Suite s) throws Exception {
        var generator = KeyPairGenerator.getInstance("EC", PROVIDER);
        generator.initialize(new ECGenParameterSpec(s.javaName));
        return generator.generateKeyPair();
    }

    void writePublic(String name, PublicKey key) throws IOException {
        var pem = Base64.getMimeEncoder(64, new byte[]{10}).encodeToString(key.getEncoded());
        Files.writeString(dir.resolve(name), "-----BEGIN PUBLIC KEY-----\n" + pem +
            "\n-----END PUBLIC KEY-----\n");
    }

    PublicKey opensslKey(Suite s, String name) throws Exception {
        String file = name + ".key";
        requireSuccess("genpkey", "-algorithm", "EC", "-pkeyopt", "group:" + s.group, "-out", file);
        String pem = requireSuccess("pkey", "-in", file, "-pubout");
        String base64 = pem.replace("-----BEGIN PUBLIC KEY-----", "")
            .replace("-----END PUBLIC KEY-----", "").replaceAll("\\s", "");
        var spec = new X509EncodedKeySpec(Base64.getDecoder().decode(base64));
        return KeyFactory.getInstance("EC", PROVIDER).generatePublic(spec);
    }

    record Trial(byte[] message, byte[] signature, String digest, boolean otherKey, String label) {}

    boolean opensslVerify(Trial t) throws Exception {
        Files.write(dir.resolve("input"), t.message);
        Files.write(dir.resolve("signature"), t.signature);
        Result r = openssl("dgst", "-" + t.digest.toLowerCase(Locale.ROOT),
            "-verify", t.otherKey ? "other.pem" : "sender.pem", "-signature", "signature", "input");
        if (r.status == 0 && r.output.equals("Verified OK")) return true;
        if (r.status == 1 && r.output.equalsIgnoreCase("Verification failure")) return false;
        throw new IOException("Unexpected OpenSSL verification result: " + r);
    }

    boolean sunVerify(Trial t, PublicKey key) throws Exception {
        var verifier = Signature.getInstance(t.digest + "withECDSA", PROVIDER);
        verifier.initVerify(key);
        verifier.update(t.message);
        return verifier.verify(t.signature);
    }

    static byte[] pattern(int size) {
        byte[] bytes = new byte[size];
        for (int i = 0; i < size; i++) bytes[i] = (byte)i;
        return bytes;
    }

    void run(Suite s, boolean sunSigns) throws Exception {
        String direction = sunSigns ? "SunEC -> OpenSSL" : "OpenSSL -> SunEC";
        PrivateKey signingKey = null;
        PublicKey sender, other;
        if (sunSigns) {
            KeyPair pair = sunKey(s);
            signingKey = pair.getPrivate();
            sender = pair.getPublic();
            other = sunKey(s).getPublic();
            writePublic("sender.pem", sender);
            writePublic("other.pem", other);
        } else {
            sender = opensslKey(s, "sender");
            other = opensslKey(s, "other");
        }
        if (sender.equals(other)) throw new IllegalStateException("Expected distinct keys");
        var inputs = new LinkedHashMap<String, byte[]>();
        inputs.put("empty", new byte[0]);
        inputs.put("text", "Mixed endings\r\nCafé — 東京\n".getBytes(UTF_8));
        inputs.put("bytes", pattern(256));
        inputs.put("long", pattern(8193));
        int accepted = 0, rejected = 0;
        for (var input : inputs.entrySet()) {
            byte[] msg = input.getValue(), sig;
            if (sunSigns) {
                var signer = Signature.getInstance(s.digest + "withECDSA", PROVIDER);
                signer.initSign(signingKey);
                signer.update(msg);
                sig = signer.sign();
            } else {
                Files.write(dir.resolve("message"), msg);
                requireSuccess("dgst", "-" + s.digest.toLowerCase(Locale.ROOT), "-sign",
                    "sender.key", "-out", "sender.sig", "message");
                sig = Files.readAllBytes(dir.resolve("sender.sig"));
            }
            byte[] changed = Arrays.copyOf(msg, Math.max(1, msg.length));
            changed[0] ^= 1;
            byte[] altered = sig.clone();
            altered[altered.length - 1] ^= 1;
            var trials = List.of(
                new Trial(msg, sig, s.digest, false, "valid"),
                new Trial(changed, sig, s.digest, false, "message"),
                new Trial(msg, altered, s.digest, false, "signature"),
                new Trial(msg, sig, s.digest, true, "key"),
                new Trial(msg, sig, s.otherDigest, false, "digest")
            );
            for (Trial t : trials) {
                boolean ok = sunSigns ? opensslVerify(t) : sunVerify(t, t.otherKey ? other : sender);
                if (ok != t.label.equals("valid")) {
                    throw new AssertionError(String.join(" ", s.javaName, direction, input.getKey(),
                        t.label, "unexpected acceptance=" + ok));
                }
                if (ok) accepted++; else rejected++;
            }
        }
        if (accepted != 4 || rejected != 16) throw new AssertionError("Incomplete test group");
        System.out.printf("%s\t%s\t%s\t%d\t%d%n", s.javaName, s.digest, direction, accepted, rejected);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("ecdsa-interop-",
            PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        try {
            var test = new Interop(dir);
            System.out.println(test.requireSuccess("version"));
            System.out.println("Java " + Runtime.version() + " / " + Security.getProvider(PROVIDER));
            System.out.println("curve\tdigest\tdirection\taccepted\trejected");
            for (Suite s : SUITES) {
                test.run(s, true);
                test.run(s, false);
            }
            System.out.println("PASS");
        } finally {
            try (var files = Files.list(dir)) {
                for (Path f : files.toList()) Files.delete(f);
            }
            Files.delete(dir);
        }
    }
}
