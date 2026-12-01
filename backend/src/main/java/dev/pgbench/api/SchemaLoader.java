package dev.pgbench.api;

import io.quarkus.runtime.StartupEvent;
import jakarta.enterprise.event.Observes;
import jakarta.inject.Singleton;
import org.eclipse.microprofile.config.inject.ConfigProperty;
import org.eclipse.microprofile.health.HealthCheck;
import org.eclipse.microprofile.health.HealthCheckResponse;
import org.eclipse.microprofile.health.Readiness;
import org.jboss.logging.Logger;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/**
 * Equivalente ao {@code pgbench -i -s N} para bancos onde o pgbench não roda (InterSystems IRIS):
 * recria as quatro tabelas com o mesmo layout do pgbench, carrega N agências, 10·N caixas e
 * 100.000·N contas com saldo zero, cria o índice de histórico e atualiza as estatísticas.
 * Ativado por {@code pgbench.init-schema=true}; enquanto carrega, o readiness fica DOWN.
 */
@Singleton
@Readiness
public class SchemaLoader implements HealthCheck {

    private static final Logger LOG = Logger.getLogger(SchemaLoader.class);
    private static final int BATCH = 5_000;
    private static final int THREADS = 4;

    private final Db db;
    private final boolean enabled;
    private final int scale;
    private volatile boolean ready;

    public SchemaLoader(Db db,
                        @ConfigProperty(name = "pgbench.init-schema") boolean enabled,
                        @ConfigProperty(name = "pgbench.scale") int scale) {
        this.db = db;
        this.enabled = enabled;
        this.scale = scale;
        this.ready = !enabled;
    }

    void onStart(@Observes StartupEvent ev) {
        if (!enabled) {
            return;
        }
        Thread.ofPlatform().name("schema-loader").start(() -> {
            try {
                load();
                ready = true;
            } catch (Exception e) {
                LOG.error("Falha ao carregar o dataset", e);
            }
        });
    }

    @Override
    public HealthCheckResponse call() {
        return HealthCheckResponse.named("pgbench-dataset").status(ready).build();
    }

    private void load() throws Exception {
        db.target();
        long t0 = System.nanoTime();
        try (Connection c = db.dataSource().getConnection(); Statement st = c.createStatement()) {
            for (String t : List.of("pgbench_history", "pgbench_tellers", "pgbench_accounts", "pgbench_branches")) {
                st.executeUpdate("DROP TABLE IF EXISTS " + t);
            }
            // Modelagem idiomática no IRIS: a PK vira a IDKEY (as linhas ficam armazenadas na ordem da chave),
            // em vez de um índice secundário + acesso à linha por ID. Reduz pela metade o custo dos range scans.
            st.execute("SET OPTION PKEY_IS_IDKEY = TRUE");
            st.executeUpdate("CREATE TABLE pgbench_history (tid INT, bid INT, aid INT, delta INT, mtime TIMESTAMP, filler CHAR(22))");
            st.executeUpdate("CREATE TABLE pgbench_tellers (tid INT NOT NULL PRIMARY KEY, bid INT, tbalance INT, filler CHAR(84))");
            st.executeUpdate("CREATE TABLE pgbench_accounts (aid INT NOT NULL PRIMARY KEY, bid INT, abalance INT, filler CHAR(84))");
            st.executeUpdate("CREATE TABLE pgbench_branches (bid INT NOT NULL PRIMARY KEY, bbalance INT, filler CHAR(88))");
            LOG.info("tabelas criadas");

            insertRange(c, "INSERT INTO pgbench_branches (bid, bbalance) VALUES (?, 0)", 1, scale, i -> 0);
            insertRange(c, "INSERT INTO pgbench_tellers (tid, bid, tbalance) VALUES (?, ?, 0)", 1, scale * 10,
                    i -> (i - 1) / 10 + 1);
        }

        int total = scale * BankRepository.ACCOUNTS_PER_BRANCH;
        int chunk = (total + THREADS - 1) / THREADS;
        ExecutorService pool = Executors.newFixedThreadPool(THREADS);
        List<Future<?>> jobs = new ArrayList<>();
        for (int k = 0; k < THREADS; k++) {
            int from = k * chunk + 1;
            int to = Math.min(total, (k + 1) * chunk);
            jobs.add(pool.submit(() -> {
                try (Connection c = db.dataSource().getConnection()) {
                    insertRange(c, "INSERT INTO pgbench_accounts (aid, bid, abalance, filler) VALUES (?, ?, 0, ' ')",
                            from, to, i -> (i - 1) / BankRepository.ACCOUNTS_PER_BRANCH + 1);
                }
                return null;
            }));
        }
        for (Future<?> f : jobs) {
            f.get();
        }
        pool.shutdown();
        LOG.infof("%d contas carregadas em %.1f s", total, (System.nanoTime() - t0) / 1e9);

        try (Connection c = db.dataSource().getConnection(); Statement st = c.createStatement()) {
            st.executeUpdate("CREATE INDEX pgbench_history_aid_idx ON pgbench_history (aid)");
            for (String t : List.of("pgbench_branches", "pgbench_tellers", "pgbench_accounts", "pgbench_history")) {
                st.execute("TUNE TABLE " + t);
            }
        }
        LOG.infof("dataset pronto (scale=%d) em %.1f s", scale, (System.nanoTime() - t0) / 1e9);
    }

    private interface BidOf {
        int of(int id);
    }

    private static void insertRange(Connection c, String sql, int from, int to, BidOf bid) throws SQLException {
        boolean twoParams = sql.chars().filter(ch -> ch == '?').count() == 2;
        c.setAutoCommit(false);
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            int n = 0;
            for (int i = from; i <= to; i++) {
                ps.setInt(1, i);
                if (twoParams) {
                    ps.setInt(2, bid.of(i));
                }
                ps.addBatch();
                if (++n % BATCH == 0) {
                    ps.executeBatch();
                    c.commit();
                }
            }
            ps.executeBatch();
            c.commit();
        } finally {
            c.setAutoCommit(true);
        }
    }
}
