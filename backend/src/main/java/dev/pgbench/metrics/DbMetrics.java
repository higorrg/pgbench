package dev.pgbench.metrics;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import jakarta.enterprise.context.ApplicationScoped;

import java.sql.SQLException;

/** Mede cada operação de banco em um histograma {@code pgbench_db_operation_seconds}. */
@ApplicationScoped
public class DbMetrics {

    public static final String TIMER_NAME = "pgbench.db.operation";

    @FunctionalInterface
    public interface SqlWork<T> {
        T run() throws SQLException;
    }

    private final MeterRegistry registry;

    public DbMetrics(MeterRegistry registry) {
        this.registry = registry;
    }

    public <T> T time(String operation, SqlWork<T> work) throws SQLException {
        Timer.Sample sample = Timer.start(registry);
        String outcome = "success";
        try {
            return work.run();
        } catch (SQLException | RuntimeException e) {
            outcome = "error";
            throw e;
        } finally {
            sample.stop(Timer.builder(TIMER_NAME)
                    .description("Latência das operações SQL executadas pelo backend")
                    .tag("operation", operation)
                    .tag("outcome", outcome)
                    .register(registry));
        }
    }
}
