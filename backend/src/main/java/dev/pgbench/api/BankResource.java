package dev.pgbench.api;

import dev.pgbench.api.BankRepository.Account;
import dev.pgbench.api.BankRepository.BranchStats;
import dev.pgbench.api.BankRepository.BranchSummary;
import dev.pgbench.api.BankRepository.HistoryEntry;
import dev.pgbench.api.BankRepository.TransactionResult;
import dev.pgbench.api.BankRepository.TransferResult;
import dev.pgbench.metrics.DbTarget;
import io.smallrye.common.annotation.RunOnVirtualThread;
import jakarta.ws.rs.DefaultValue;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.NotFoundException;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.QueryParam;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.Consumes;
import org.eclipse.microprofile.config.inject.ConfigProperty;

import java.sql.SQLException;
import java.util.List;
import java.util.Map;

@Path("/api")
@Produces(MediaType.APPLICATION_JSON)
@Consumes(MediaType.APPLICATION_JSON)
@RunOnVirtualThread
public class BankResource {

    public record TransactionRequest(int aid, int tid, int bid, int delta) {
    }

    public record TransferRequest(int fromAid, int toAid, int amount) {
    }

    private final BankRepository repo;
    private final int scale;

    public BankResource(BankRepository repo, @ConfigProperty(name = "pgbench.scale") int scale) {
        this.repo = repo;
        this.scale = scale;
    }

    @GET
    @Path("/info")
    public Map<String, Object> info() throws SQLException {
        return Map.of(
                "dbTarget", DbTarget.get(),
                "version", repo.serverVersion(),
                "scale", scale,
                "branches", scale,
                "tellers", scale * 10,
                "accounts", scale * BankRepository.ACCOUNTS_PER_BRANCH);
    }

    @GET
    @Path("/accounts/{aid}")
    public Account account(@PathParam("aid") int aid) throws SQLException {
        return repo.findAccount(aid).orElseThrow(NotFoundException::new);
    }

    @GET
    @Path("/accounts/{aid}/history")
    public List<HistoryEntry> history(@PathParam("aid") int aid,
                                      @QueryParam("limit") @DefaultValue("20") int limit) throws SQLException {
        return repo.history(aid, Math.min(limit, 100));
    }

    @POST
    @Path("/transactions")
    public TransactionResult transaction(TransactionRequest req) throws SQLException {
        return repo.tpcb(req.aid(), req.tid(), req.bid(), req.delta());
    }

    @POST
    @Path("/transfers")
    public TransferResult transfer(TransferRequest req) throws SQLException {
        if (req.fromAid() == req.toAid()) {
            throw new jakarta.ws.rs.BadRequestException("fromAid == toAid");
        }
        return repo.transfer(req.fromAid(), req.toAid(), req.amount());
    }

    @GET
    @Path("/branches/{bid}")
    public BranchSummary branch(@PathParam("bid") int bid) throws SQLException {
        return repo.branchSummary(bid).orElseThrow(NotFoundException::new);
    }

    @GET
    @Path("/branches/{bid}/top-accounts")
    public List<Account> topAccounts(@PathParam("bid") int bid,
                                     @QueryParam("limit") @DefaultValue("10") int limit) throws SQLException {
        return repo.topAccounts(bid, Math.min(limit, 100));
    }

    @GET
    @Path("/branches/{bid}/stats")
    public BranchStats stats(@PathParam("bid") int bid) throws SQLException {
        return repo.branchStats(bid);
    }
}
