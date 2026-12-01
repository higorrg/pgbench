package dev.pgbench.api;

import dev.pgbench.metrics.DbMetrics;
import jakarta.enterprise.context.ApplicationScoped;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Acesso JDBC puro às tabelas do pgbench (sem ORM, para que o custo medido seja o do banco).
 * Contas de uma agência ocupam o intervalo contíguo de aid [(bid-1)*100000+1, bid*100000],
 * o que permite consultas por agência usando o índice da PK.
 *
 * O SQL é o mesmo para pgrust e postgres. No InterSystems IRIS só muda o que o dialeto exige:
 * não há {@code UPDATE ... RETURNING} (usa-se UPDATE seguido de SELECT na mesma transação,
 * exatamente como o script tpcb-like do pgbench) e {@code ::text} vira {@code CAST}.
 */
@ApplicationScoped
public class BankRepository {

    static final int ACCOUNTS_PER_BRANCH = 100_000;

    private final Db db;
    private final javax.sql.DataSource ds;
    private final boolean iris;
    private final DbMetrics metrics;

    public BankRepository(Db db, DbMetrics metrics) {
        this.db = db;
        this.ds = db.dataSource();
        this.iris = db.isIris();
        this.metrics = metrics;
    }

    public record Account(int aid, int bid, int balance) {
    }

    public record BranchSummary(int bid, long branchBalance, int tellers, long tellersBalance) {
    }

    public record BranchStats(int bid, long accounts, double avgBalance, int minBalance, int maxBalance) {
    }

    public record HistoryEntry(int tid, int bid, int aid, int delta, String mtime) {
    }

    public record TransactionResult(int aid, int newBalance) {
    }

    public record TransferResult(int fromAid, int fromBalance, int toAid, int toBalance) {
    }

    public Optional<Account> findAccount(int aid) throws SQLException {
        return metrics.time("select_account", () -> {
            try (Connection c = ds.getConnection();
                 PreparedStatement ps = c.prepareStatement(
                         "SELECT aid, bid, abalance FROM pgbench_accounts WHERE aid = ?")) {
                ps.setInt(1, aid);
                try (ResultSet rs = ps.executeQuery()) {
                    return rs.next()
                            ? Optional.of(new Account(rs.getInt(1), rs.getInt(2), rs.getInt(3)))
                            : Optional.empty();
                }
            }
        });
    }

    /** Transação TPC-B, idêntica ao script padrão do pgbench ("tpcb-like"). */
    public TransactionResult tpcb(int aid, int tid, int bid, int delta) throws SQLException {
        return metrics.time("tpcb_transaction", () -> {
            try (Connection c = ds.getConnection()) {
                c.setAutoCommit(false);
                try {
                    int balance = adjust(c, aid, delta);
                    update(c, "UPDATE pgbench_tellers SET tbalance = tbalance + ? WHERE tid = ?", delta, tid);
                    update(c, "UPDATE pgbench_branches SET bbalance = bbalance + ? WHERE bid = ?", delta, bid);
                    try (PreparedStatement ps = c.prepareStatement(
                            "INSERT INTO pgbench_history (tid, bid, aid, delta, mtime) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)")) {
                        ps.setInt(1, tid);
                        ps.setInt(2, bid);
                        ps.setInt(3, aid);
                        ps.setInt(4, delta);
                        ps.executeUpdate();
                    }
                    c.commit();
                    return new TransactionResult(aid, balance);
                } catch (SQLException | RuntimeException e) {
                    c.rollback();
                    throw e;
                } finally {
                    c.setAutoCommit(true);
                }
            }
        });
    }

    /** Transferência entre duas contas; trava as linhas em ordem de aid para evitar deadlock. */
    public TransferResult transfer(int fromAid, int toAid, int amount) throws SQLException {
        return metrics.time("transfer", () -> {
            try (Connection c = ds.getConnection()) {
                c.setAutoCommit(false);
                try {
                    int first = Math.min(fromAid, toAid);
                    int second = Math.max(fromAid, toAid);
                    int firstBalance = adjust(c, first, first == fromAid ? -amount : amount);
                    int secondBalance = adjust(c, second, second == fromAid ? -amount : amount);
                    c.commit();
                    return first == fromAid
                            ? new TransferResult(fromAid, firstBalance, toAid, secondBalance)
                            : new TransferResult(fromAid, secondBalance, toAid, firstBalance);
                } catch (SQLException | RuntimeException e) {
                    c.rollback();
                    throw e;
                } finally {
                    c.setAutoCommit(true);
                }
            }
        });
    }

    public Optional<BranchSummary> branchSummary(int bid) throws SQLException {
        return metrics.time("branch_summary", () -> {
            try (Connection c = ds.getConnection();
                 PreparedStatement ps = c.prepareStatement("""
                         SELECT b.bid, b.bbalance, count(t.tid), coalesce(sum(t.tbalance), 0)
                           FROM pgbench_branches b
                           LEFT JOIN pgbench_tellers t ON t.bid = b.bid
                          WHERE b.bid = ?
                          GROUP BY b.bid, b.bbalance""")) {
                ps.setInt(1, bid);
                try (ResultSet rs = ps.executeQuery()) {
                    return rs.next()
                            ? Optional.of(new BranchSummary(rs.getInt(1), rs.getLong(2), rs.getInt(3), rs.getLong(4)))
                            : Optional.empty();
                }
            }
        });
    }

    /** Consulta "pesada": range scan de 100 mil linhas + ordenação. */
    public List<Account> topAccounts(int bid, int limit) throws SQLException {
        return metrics.time("top_accounts", () -> {
            try (Connection c = ds.getConnection();
                 PreparedStatement ps = c.prepareStatement("""
                         SELECT aid, bid, abalance FROM pgbench_accounts
                          WHERE aid BETWEEN ? AND ?
                          ORDER BY abalance DESC, aid
                          LIMIT ?""")) {
                ps.setInt(1, (bid - 1) * ACCOUNTS_PER_BRANCH + 1);
                ps.setInt(2, bid * ACCOUNTS_PER_BRANCH);
                ps.setInt(3, limit);
                List<Account> out = new ArrayList<>(limit);
                try (ResultSet rs = ps.executeQuery()) {
                    while (rs.next()) {
                        out.add(new Account(rs.getInt(1), rs.getInt(2), rs.getInt(3)));
                    }
                }
                return out;
            }
        });
    }

    /** Agregação sobre as 100 mil contas da agência. */
    public BranchStats branchStats(int bid) throws SQLException {
        return metrics.time("branch_stats", () -> {
            try (Connection c = ds.getConnection();
                 PreparedStatement ps = c.prepareStatement("""
                         SELECT count(*), coalesce(avg(abalance), 0), coalesce(min(abalance), 0), coalesce(max(abalance), 0)
                           FROM pgbench_accounts
                          WHERE aid BETWEEN ? AND ?""")) {
                ps.setInt(1, (bid - 1) * ACCOUNTS_PER_BRANCH + 1);
                ps.setInt(2, bid * ACCOUNTS_PER_BRANCH);
                try (ResultSet rs = ps.executeQuery()) {
                    rs.next();
                    return new BranchStats(bid, rs.getLong(1), rs.getDouble(2), rs.getInt(3), rs.getInt(4));
                }
            }
        });
    }

    public List<HistoryEntry> history(int aid, int limit) throws SQLException {
        return metrics.time("account_history", () -> {
            try (Connection c = ds.getConnection();
                 PreparedStatement ps = c.prepareStatement("""
                         SELECT h.tid, h.bid, h.aid, h.delta, %s FROM pgbench_history h
                          WHERE h.aid = ?
                          ORDER BY h.mtime DESC
                          LIMIT ?""".formatted(iris ? "CAST(h.mtime AS VARCHAR(30))" : "h.mtime::text"))) {
                ps.setInt(1, aid);
                ps.setInt(2, limit);
                List<HistoryEntry> out = new ArrayList<>();
                try (ResultSet rs = ps.executeQuery()) {
                    while (rs.next()) {
                        out.add(new HistoryEntry(rs.getInt(1), rs.getInt(2), rs.getInt(3), rs.getInt(4), rs.getString(5)));
                    }
                }
                return out;
            }
        });
    }

    public String serverVersion() throws SQLException {
        return db.serverVersion();
    }

    private int adjust(Connection c, int aid, int delta) throws SQLException {
        if (iris) {
            update(c, "UPDATE pgbench_accounts SET abalance = abalance + ? WHERE aid = ?", delta, aid);
            try (PreparedStatement ps = c.prepareStatement("SELECT abalance FROM pgbench_accounts WHERE aid = ?")) {
                ps.setInt(1, aid);
                try (ResultSet rs = ps.executeQuery()) {
                    rs.next();
                    return rs.getInt(1);
                }
            }
        }
        try (PreparedStatement ps = c.prepareStatement(
                "UPDATE pgbench_accounts SET abalance = abalance + ? WHERE aid = ? RETURNING abalance")) {
            ps.setInt(1, delta);
            ps.setInt(2, aid);
            try (ResultSet rs = ps.executeQuery()) {
                if (!rs.next()) {
                    throw new NotFound("account " + aid);
                }
                return rs.getInt(1);
            }
        }
    }

    private static void update(Connection c, String sql, int delta, int id) throws SQLException {
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setInt(1, delta);
            ps.setInt(2, id);
            if (ps.executeUpdate() == 0) {
                throw new NotFound(sql + " id=" + id);
            }
        }
    }

    public static final class NotFound extends RuntimeException {
        public NotFound(String what) {
            super("not found: " + what);
        }
    }
}
