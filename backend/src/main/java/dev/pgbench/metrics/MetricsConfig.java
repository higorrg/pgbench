package dev.pgbench.metrics;

import dev.pgbench.api.Db;
import io.micrometer.core.instrument.Meter;
import io.micrometer.core.instrument.config.MeterFilter;
import io.micrometer.core.instrument.distribution.DistributionStatisticConfig;
import jakarta.enterprise.inject.Produces;
import jakarta.inject.Singleton;
import org.eclipse.microprofile.config.inject.ConfigProperty;
import org.jboss.logging.Logger;

import java.time.Duration;

/**
 * Configura as métricas para comparação entre bancos:
 * - tags comuns {@code db_target} (pgrust | postgres | iris) e {@code pool_size} em todas as séries;
 * - buckets de histograma fixos e idênticos para HTTP e operações de banco,
 *   para que os histogramas dos experimentos sejam diretamente comparáveis.
 */
public class MetricsConfig {

    private static final Logger LOG = Logger.getLogger(MetricsConfig.class);

    /** Limites dos buckets (le) em milissegundos. */
    static final double[] BUCKETS_MS = {
            0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 50, 75, 100, 150, 250, 500, 750,
            1000, 2500, 5000, 10000
    };

    @Produces
    @Singleton
    public MeterFilter commonTags(Db db,
                                  @ConfigProperty(name = "DB_POOL_SIZE", defaultValue = "20") String poolSize) {
        String target = db.target();
        LOG.infof("Métricas serão publicadas com db_target=%s pool_size=%s", target, poolSize);
        return MeterFilter.commonTags(io.micrometer.core.instrument.Tags.of("db_target", target, "pool_size", poolSize));
    }

    @Produces
    @Singleton
    public MeterFilter histograms() {
        double[] slosNanos = new double[BUCKETS_MS.length];
        for (int i = 0; i < BUCKETS_MS.length; i++) {
            slosNanos[i] = BUCKETS_MS[i] * 1_000_000;
        }
        return new MeterFilter() {
            @Override
            public DistributionStatisticConfig configure(Meter.Id id, DistributionStatisticConfig config) {
                String name = id.getName();
                if (name.equals("http.server.requests") || name.equals(DbMetrics.TIMER_NAME)) {
                    return DistributionStatisticConfig.builder()
                            .percentilesHistogram(false)
                            .serviceLevelObjectives(slosNanos)
                            .expiry(Duration.ofMinutes(1))
                            .build()
                            .merge(config);
                }
                return config;
            }
        };
    }
}
