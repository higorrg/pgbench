package dev.pgbench.api;

import dev.pgbench.metrics.DbTarget;
import io.agroal.api.AgroalDataSource;
import io.quarkus.agroal.DataSource;
import io.quarkus.arc.InjectableInstance;
import jakarta.inject.Singleton;
import org.eclipse.microprofile.config.inject.ConfigProperty;
import org.jboss.logging.Logger;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Optional;

/**
 * Datasource ativo e identificação do banco alvo (pgrust | postgres | iris).
 * O tipo de datasource é fixado em build no Quarkus, então existem dois
 * (PostgreSQL e IRIS) e apenas um fica ativo em runtime.
 */
@Singleton
public class Db {

    private static final Logger LOG = Logger.getLogger(Db.class);

    private final AgroalDataSource ds;
    private final boolean iris;
    private volatile String target;
    private final Optional<String> configuredTarget;

    public Db(@ConfigProperty(name = "pgbench.db-kind") String kind,
              @ConfigProperty(name = "pgbench.db-target") Optional<String> configuredTarget,
              InjectableInstance<AgroalDataSource> postgres,
              @DataSource("iris") InjectableInstance<AgroalDataSource> irisDs) {
        this.iris = "iris".equalsIgnoreCase(kind);
        this.ds = iris ? irisDs.get() : postgres.get();
        this.configuredTarget = configuredTarget.filter(s -> !s.isBlank());
    }

    public AgroalDataSource dataSource() {
        return ds;
    }

    public boolean isIris() {
        return iris;
    }

    /** Detecta o alvo uma única vez, aguardando o banco ficar disponível. */
    public synchronized String target() {
        if (target == null) {
            target = configuredTarget.orElseGet(this::detect);
            DbTarget.set(target);
        }
        return target;
    }

    public String serverVersion() throws SQLException {
        try (Connection c = ds.getConnection()) {
            if (iris) {
                return c.getMetaData().getDatabaseProductName() + " " + c.getMetaData().getDatabaseProductVersion();
            }
            try (Statement st = c.createStatement(); ResultSet rs = st.executeQuery("SELECT version()")) {
                rs.next();
                return rs.getString(1);
            }
        }
    }

    private String detect() {
        for (int attempt = 1; attempt <= 60; attempt++) {
            try {
                String version = serverVersion();
                LOG.infof("Banco conectado: %s", version);
                if (iris) {
                    return "iris";
                }
                return version.toLowerCase().contains("pgrust") ? "pgrust" : "postgres";
            } catch (Exception e) {
                LOG.warnf("Aguardando banco para detectar db_target (tentativa %d): %s", attempt, e.getMessage());
                try {
                    Thread.sleep(2000);
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
        return "unknown";
    }
}
