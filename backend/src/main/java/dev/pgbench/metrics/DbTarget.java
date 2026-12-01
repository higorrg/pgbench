package dev.pgbench.metrics;

/** Nome do banco alvo detectado na inicialização (pgrust | postgres | iris). */
public final class DbTarget {

    private static volatile String value = "unknown";

    private DbTarget() {
    }

    public static void set(String target) {
        value = target;
    }

    public static String get() {
        return value;
    }
}
