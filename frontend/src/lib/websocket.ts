import { DBState, SQLStatementResult } from "./api";

export interface Diagnostic {
  file: string;
  line: number | null;
  column: number | null;
  message: string;
  severity: "error" | "warning" | "note";
}

export interface SQLResultEvent {
  filename: string;
  results: SQLStatementResult[];
  error: string | null;
  total_duration_ms: number;
}

export interface ExecutionCallbacks {
  onConnect?: () => void;
  onStarted?: (executionId: string) => void;
  onStdout?: (chunk: string) => void;
  onStderr?: (chunk: string) => void;
  onDiagnostics?: (diagnostics: Diagnostic[]) => void;
  onSqlResult?: (event: SQLResultEvent) => void;
  onDbState?: (state: DBState) => void;
  onStatus?: (status: string) => void;
  onExitCode?: (code: number) => void;
  onTimeout?: (message: string) => void;
  onError?: (message: string) => void;
  onFinished?: () => void;
  onClose?: () => void;
}

export class ExecutionSocketClient {
  private ws: WebSocket | null = null;
  private workspaceId: string;
  private token: string;
  private callbacks: ExecutionCallbacks;
  private manuallyClosed = false;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(workspaceId: string, token: string, callbacks: ExecutionCallbacks) {
    this.workspaceId = workspaceId;
    this.token = token;
    this.callbacks = callbacks;
  }

  connect(): void {
    this.manuallyClosed = false;
    const wsBase = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
    const url = `${wsBase}/ws/executions/${this.workspaceId}?token=${encodeURIComponent(this.token)}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.callbacks.onConnect?.();
    };

    this.ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        switch (msg.type) {
          case "execution_started":
            this.callbacks.onStarted?.(msg.execution_id);
            break;
          case "stdout_chunk":
            this.callbacks.onStdout?.(msg.data ?? "");
            break;
          case "stderr_chunk":
            this.callbacks.onStderr?.(msg.data ?? "");
            break;
          case "compiler_diagnostics":
            this.callbacks.onDiagnostics?.(msg.diagnostics ?? []);
            break;
          case "sql_result":
            this.callbacks.onSqlResult?.({
              filename: msg.filename ?? "console.sql",
              results: msg.results ?? [],
              error: msg.error ?? null,
              total_duration_ms: msg.total_duration_ms ?? 0,
            });
            break;
          case "db_state":
            if (msg.state) {
              this.callbacks.onDbState?.(msg.state);
            }
            break;
          case "execution_status":
            this.callbacks.onStatus?.(msg.status ?? "");
            break;
          case "exit_code":
            this.callbacks.onExitCode?.(msg.code ?? 0);
            break;
          case "timeout":
            this.callbacks.onTimeout?.(msg.message ?? "Execution timed out.");
            break;
          case "error":
            this.callbacks.onError?.(msg.message ?? "Unknown error.");
            break;
          case "execution_finished":
            this.callbacks.onFinished?.();
            break;
        }
      } catch {
        // Ignore malformed frames
      }
    };

    this.ws.onclose = () => {
      this.callbacks.onClose?.();
      if (!this.manuallyClosed) {
        this.reconnectTimer = setTimeout(() => this.connect(), 2000);
      }
    };
  }

  isOpen(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  startExecution(startFile: string): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "start_execution", start_file: startFile }));
    }
  }

  runSql(sql: string, filename = "console.sql"): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "run_sql", sql, filename }));
    }
  }

  refreshDb(): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "refresh_db" }));
    }
  }

  sendStdin(data: string): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "stdin", data }));
    }
  }

  cancelExecution(): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "cancel_execution" }));
    }
  }

  disconnect(): void {
    this.manuallyClosed = true;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.ws?.close();
    this.ws = null;
  }
}
