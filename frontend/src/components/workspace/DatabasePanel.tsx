"use client";

import { useState } from "react";
import { Database, Play, RefreshCw, RotateCcw, Table2, TerminalSquare } from "lucide-react";
import { DBState, SQLStatementResult } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";

interface DatabasePanelProps {
  dbState: DBState | null;
  sqlResults: SQLStatementResult[];
  sqlError: string | null;
  lastSqlDurationMs: number | null;
  lastSqlFilename: string | null;
  wsConnected: boolean;
  onRunSql: (sql: string) => void;
  onRefreshDb: () => void;
  onResetDb: () => Promise<void>;
}

export function DatabasePanel({
  dbState,
  sqlResults,
  sqlError,
  lastSqlDurationMs,
  lastSqlFilename,
  wsConnected,
  onRunSql,
  onRefreshDb,
  onResetDb,
}: DatabasePanelProps) {
  const [quickSql, setQuickSql] = useState("SELECT * FROM students;");
  const [selectedTable, setSelectedTable] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);

  const tables = dbState?.tables || [];
  const activeTable =
    tables.find((t) => t.table_name === selectedTable) || tables[0] || null;

  const handleReset = async () => {
    setResetting(true);
    try {
      await onResetDb();
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto bg-[#0b1120] p-3 text-slate-100">
      {/* Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan-900/60 bg-slate-900/90 px-3 py-2">
        <div className="flex items-center gap-2 text-xs">
          <Database className="h-4 w-4 text-cyan-400" />
          <span className="font-semibold text-cyan-200">
            {dbState?.db_name || "Isolated PostgreSQL"}
          </span>
          {dbState?.db_user && (
            <Badge variant="outline" className="border-cyan-800 bg-cyan-950/60 text-cyan-300">
              role: {dbState.db_user}
            </Badge>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onRefreshDb}
            disabled={!wsConnected}
            className="h-7 px-2 text-[11px] bg-slate-800 border-slate-700 text-slate-200 hover:bg-slate-700 gap-1"
          >
            <RefreshCw className="h-3 w-3" />
            Refresh
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={handleReset}
            disabled={resetting}
            className="h-7 px-2 text-[11px] bg-slate-800 border-rose-800/70 text-rose-300 hover:bg-rose-950/60 gap-1"
          >
            <RotateCcw className="h-3 w-3" />
            {resetting ? "Resetting..." : "Reset DB"}
          </Button>
        </div>
      </div>

      {/* Quick Interactive SQL Command Console (WebSocket) */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 space-y-2">
        <div className="flex items-center justify-between text-[11px] text-slate-400">
          <span className="flex items-center gap-1.5 font-medium text-cyan-300">
            <TerminalSquare className="h-3.5 w-3.5" />
            Interactive SQL Command (WebSocket)
          </span>
          <span>Ctrl+Enter / Click Run</span>
        </div>
        <Textarea
          rows={3}
          value={quickSql}
          onChange={(e) => setQuickSql(e.target.value)}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
              e.preventDefault();
              if (quickSql.trim()) onRunSql(quickSql);
            }
          }}
          placeholder="SELECT table_name FROM information_schema.tables WHERE table_schema='public';"
          className="min-h-[64px] border-slate-700 bg-slate-950 font-mono text-xs text-cyan-100 placeholder:text-slate-500"
        />
        <div className="flex items-center justify-between">
          <span className="text-[10px] text-slate-500">
            Java env: <code>JDBC_URL</code>, <code>DB_USER</code>, <code>DB_PASSWORD</code>
          </span>
          <Button
            type="button"
            variant="teal"
            size="sm"
            onClick={() => quickSql.trim() && onRunSql(quickSql)}
            disabled={!wsConnected || !quickSql.trim()}
            className="h-7 px-3 text-xs gap-1"
          >
            <Play className="h-3 w-3" />
            Execute SQL
          </Button>
        </div>
      </div>

      {/* Latest SQL Execution Results */}
      {(sqlError || sqlResults.length > 0) && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 space-y-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-semibold text-emerald-300">
              Query Output {lastSqlFilename ? `(${lastSqlFilename})` : ""}
            </span>
            {lastSqlDurationMs !== null && (
              <span className="text-slate-400">{lastSqlDurationMs} ms</span>
            )}
          </div>

          {sqlError && (
            <div className="rounded border border-rose-800 bg-rose-950/60 p-2 text-xs text-rose-300 whitespace-pre-wrap">
              {sqlError}
            </div>
          )}

          {sqlResults.map((res, idx) => (
            <div key={idx} className="rounded border border-slate-800 bg-slate-950/90 p-2 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <code className="text-cyan-300 truncate max-w-[260px]" title={res.statement}>
                  {res.statement}
                </code>
                <div className="flex items-center gap-1.5">
                  <Badge variant="outline" className="border-slate-700 bg-slate-900 text-slate-300">
                    {res.command}
                  </Badge>
                  <span className="text-slate-400">
                    affected={res.affected_rows} · {res.duration_ms}ms
                  </span>
                </div>
              </div>

              {res.columns.length > 0 && (
                <div className="overflow-x-auto max-h-48 rounded border border-slate-800">
                  <table className="w-full border-collapse text-left text-[11px]">
                    <thead className="sticky top-0 bg-slate-900 text-cyan-200">
                      <tr>
                        {res.columns.map((col) => (
                          <th key={col} className="border-b border-slate-800 px-2.5 py-1.5 font-semibold">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {res.rows.map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-slate-900/60">
                          {res.columns.map((col) => (
                            <td key={col} className="px-2.5 py-1 text-slate-200 whitespace-nowrap">
                              {row[col] === null || row[col] === undefined ? (
                                <span className="italic text-slate-500">NULL</span>
                              ) : (
                                String(row[col])
                              )}
                            </td>
                          ))}
                        </tr>
                      ))}
                      {res.rows.length === 0 && (
                        <tr>
                          <td
                            colSpan={res.columns.length}
                            className="px-2.5 py-2 text-center text-slate-500"
                          >
                            0 rows returned
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Live Database Tables Viewer (auto-updated after Java JDBC OR SQL runs) */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 space-y-2">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
            <Table2 className="h-3.5 w-3.5 text-cyan-400" />
            Live Sandbox Tables ({tables.length})
          </span>
          <span className="text-[10px] text-slate-400">
            Auto-syncs on Java JDBC &amp; SQL runs
          </span>
        </div>

        {tables.length === 0 ? (
          <div className="rounded border border-dashed border-slate-800 p-4 text-center text-xs text-slate-400">
            No tables in public schema yet. Run a CREATE TABLE command or Java JDBC code!
          </div>
        ) : (
          <>
            <div className="flex flex-wrap gap-1.5">
              {tables.map((t) => {
                const isSelected = activeTable?.table_name === t.table_name;
                return (
                  <button
                    key={t.table_name}
                    type="button"
                    onClick={() => setSelectedTable(t.table_name)}
                    className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                      isSelected
                        ? "border-cyan-500 bg-cyan-950/80 text-cyan-200"
                        : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {t.table_name} ({t.row_count})
                  </button>
                );
              })}
            </div>

            {activeTable && (
              <div className="space-y-2 pt-1">
                <div className="flex flex-wrap gap-1.5 text-[10px]">
                  {activeTable.columns.map((c) => (
                    <span
                      key={c.name}
                      className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5 text-slate-300"
                    >
                      <strong className="text-cyan-300">{c.name}</strong>: {c.data_type}
                    </span>
                  ))}
                </div>

                {activeTable.preview_columns.length > 0 && (
                  <div className="overflow-x-auto max-h-56 rounded border border-slate-800">
                    <table className="w-full border-collapse text-left text-[11px]">
                      <thead className="sticky top-0 bg-slate-950 text-cyan-300">
                        <tr>
                          {activeTable.preview_columns.map((col) => (
                            <th key={col} className="border-b border-slate-800 px-2.5 py-1.5 font-semibold">
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70 bg-slate-950/60">
                        {activeTable.preview_rows.map((row, idx) => (
                          <tr key={idx} className="hover:bg-slate-900">
                            {activeTable.preview_columns.map((col) => (
                              <td key={col} className="px-2.5 py-1 text-slate-200 whitespace-nowrap">
                                {row[col] === null || row[col] === undefined ? (
                                  <span className="italic text-slate-500">NULL</span>
                                ) : (
                                  String(row[col])
                                )}
                              </td>
                            ))}
                          </tr>
                        ))}
                        {activeTable.preview_rows.length === 0 && (
                          <tr>
                            <td
                              colSpan={activeTable.preview_columns.length}
                              className="px-2.5 py-2 text-center text-slate-500"
                            >
                              Table is empty (0 rows)
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
