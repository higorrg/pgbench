package dev.pgbench.api;

import jakarta.ws.rs.core.Response;
import org.jboss.logging.Logger;
import org.jboss.resteasy.reactive.server.ServerExceptionMapper;

import java.sql.SQLException;
import java.util.Map;

public class ErrorMappers {

    private static final Logger LOG = Logger.getLogger(ErrorMappers.class);

    @ServerExceptionMapper
    public Response notFound(BankRepository.NotFound e) {
        return Response.status(404).entity(Map.of("error", e.getMessage())).build();
    }

    @ServerExceptionMapper
    public Response sql(SQLException e) {
        LOG.warnf("SQL error [%s]: %s", e.getSQLState(), e.getMessage());
        return Response.status(503)
                .entity(Map.of("error", String.valueOf(e.getMessage()), "sqlState", String.valueOf(e.getSQLState())))
                .build();
    }
}
