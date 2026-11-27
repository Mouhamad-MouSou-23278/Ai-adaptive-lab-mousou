"use client";

import { useRef, useState, useSyncExternalStore } from "react";
import {
  Bot,
  Compass,
  GripHorizontal,
  Maximize2,
  Minimize2,
  PanelLeft,
  PanelRight,
  PictureInPicture2,
  X,
} from "lucide-react";
import { FileInfo, ProposedEdit } from "@/lib/api";
import { Diagnostic } from "@/lib/websocket";
import { ChatItem, WorkspaceAIChat } from "@/components/workspace/WorkspaceAIChat";
import { AdaptiveTutorPanel } from "@/components/workspace/AdaptiveTutorPanel";

type DockMode = "floating" | "dock-right" | "dock-left";

interface Geometry {
  x: number;
  y: number;
  w: number;
  h: number;
  dock: DockMode;
  minimized: boolean;
}

const STORAGE_KEY = "labcloud_ai_window_geo_v1";

const DEFAULT_GEO: Geometry = {
  x: 740,
  y: 72,
  w: 410,
  h: 580,
  dock: "dock-right",
  minimized: false,
};

function loadInitialGeo(): Geometry {
  if (typeof window === "undefined") return DEFAULT_GEO;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return {
        ...DEFAULT_GEO,
        x: Math.max(40, window.innerWidth - 440),
        h: Math.max(380, window.innerHeight - 100),
      };
    }
    const parsed = JSON.parse(raw) as Partial<Geometry>;
    return {
      x: typeof parsed.x === "number" ? parsed.x : DEFAULT_GEO.x,
      y: typeof parsed.y === "number" ? parsed.y : DEFAULT_GEO.y,
      w: typeof parsed.w === "number" ? Math.max(320, Math.min(760, parsed.w)) : DEFAULT_GEO.w,
      h: typeof parsed.h === "number" ? Math.max(280, Math.min(900, parsed.h)) : DEFAULT_GEO.h,
      dock: parsed.dock === "floating" || parsed.dock === "dock-left" || parsed.dock === "dock-right"
        ? parsed.dock
        : "dock-right",
      minimized: Boolean(parsed.minimized),
    };
  } catch {
    return DEFAULT_GEO;
  }
}

const emptySubscribe = () => () => {};

interface FloatingAssistantWindowProps {
  open: boolean;
  onClose: () => void;
  workspaceId: string;
  files: FileInfo[];
  activeFile: string | null;
  activeCode: string;
  selectionText: string | null;
  selectionRange: { startLine: number; endLine: number } | null;
  terminalStdout: string;
  terminalStderr: string;
  diagnostics: Diagnostic[];
  sqlError: string | null;
  autoFixing: boolean;
  onTriggerAutoFix: () => void;
  onReviewProposedEdit: (chatId: string, edit: ProposedEdit) => void;
  onRejectInlineEdit: (chatId: string) => void;
  chatMessages: ChatItem[];
  onChatMessagesChange: React.Dispatch<React.SetStateAction<ChatItem[]>>;
}

export function FloatingAssistantWindow({
  open,
  onClose,
  workspaceId,
  files,
  activeFile,
  activeCode,
  selectionText,
  selectionRange,
  terminalStdout,
  terminalStderr,
  diagnostics,
  sqlError,
  autoFixing,
  onTriggerAutoFix,
  onReviewProposedEdit,
  onRejectInlineEdit,
  chatMessages,
  onChatMessagesChange,
}: FloatingAssistantWindowProps) {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );

  const [geo, setGeo] = useState<Geometry>(loadInitialGeo);
  const [activeTab, setActiveTab] = useState<"ide-chat" | "tutor">("ide-chat");

  const dragStartRef = useRef<{
    pointerX: number;
    pointerY: number;
    startX: number;
    startY: number;
    startW: number;
    startH: number;
    mode: "move" | "resize-e" | "resize-s" | "resize-se" | "resize-w";
  } | null>(null);

  const persistGeo = (next: Geometry) => {
    setGeo(next);
    if (typeof window !== "undefined") {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
    }
  };

  if (!open || !isClient) return null;

  const beginPointerGesture = (
    e: React.PointerEvent<HTMLElement>,
    mode: "move" | "resize-e" | "resize-s" | "resize-se" | "resize-w"
  ) => {
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragStartRef.current = {
      pointerX: e.clientX,
      pointerY: e.clientY,
      startX: geo.x,
      startY: geo.y,
      startW: geo.w,
      startH: geo.h,
      mode,
    };
  };

  const onPointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const start = dragStartRef.current;
    if (!start) return;

    const dx = e.clientX - start.pointerX;
    const dy = e.clientY - start.pointerY;
    const maxW = Math.max(360, window.innerWidth - 32);
    const maxH = Math.max(300, window.innerHeight - 32);

    if (start.mode === "move") {
      const nextX = Math.max(8, Math.min(window.innerWidth - geo.w - 8, start.startX + dx));
      const nextY = Math.max(8, Math.min(window.innerHeight - 60, start.startY + dy));
      setGeo((prev) => ({ ...prev, dock: "floating", x: nextX, y: nextY }));
    } else if (start.mode === "resize-e") {
      const nextW = Math.max(320, Math.min(maxW, start.startW + dx));
      setGeo((prev) => ({ ...prev, w: nextW }));
    } else if (start.mode === "resize-s") {
      const nextH = Math.max(260, Math.min(maxH, start.startH + dy));
      setGeo((prev) => ({ ...prev, h: nextH }));
    } else if (start.mode === "resize-se") {
      const nextW = Math.max(320, Math.min(maxW, start.startW + dx));
      const nextH = Math.max(260, Math.min(maxH, start.startH + dy));
      setGeo((prev) => ({ ...prev, w: nextW, h: nextH }));
    } else if (start.mode === "resize-w") {
      const nextW = Math.max(320, Math.min(maxW, start.startW - dx));
      const deltaW = start.startW - nextW;
      setGeo((prev) => ({ ...prev, w: nextW, x: Math.max(8, start.startX + deltaW) }));
    }
  };

  const endPointerGesture = (e: React.PointerEvent<HTMLElement>) => {
    if (!dragStartRef.current) return;
    const wasMove = dragStartRef.current.mode === "move";
    dragStartRef.current = null;
    try {
      (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {
      // ignore if not captured
    }

    // Edge snap detection when dragging close to left/right viewport edge
    if (wasMove && typeof window !== "undefined") {
      if (geo.x <= 18) {
        persistGeo({ ...geo, dock: "dock-left" });
        return;
      }
      if (geo.x + geo.w >= window.innerWidth - 18) {
        persistGeo({ ...geo, dock: "dock-right" });
        return;
      }
    }
    persistGeo(geo);
  };

  const positionStyle: React.CSSProperties =
    geo.dock === "dock-right"
      ? {
          position: "fixed",
          top: 56,
          right: 8,
          bottom: 8,
          width: geo.w,
          height: geo.minimized ? 44 : "calc(100vh - 64px)",
          zIndex: 45,
        }
      : geo.dock === "dock-left"
      ? {
          position: "fixed",
          top: 56,
          left: 8,
          bottom: 8,
          width: geo.w,
          height: geo.minimized ? 44 : "calc(100vh - 64px)",
          zIndex: 45,
        }
      : {
          position: "fixed",
          left: geo.x,
          top: geo.y,
          width: geo.w,
          height: geo.minimized ? 44 : geo.h,
          zIndex: 45,
        };

  return (
    <aside
      style={positionStyle}
      className="flex flex-col rounded-xl border border-indigo-200 bg-white shadow-2xl overflow-hidden"
      aria-label="Floating AI & Adaptive Assistant Window"
    >
      {/* Draggable Title Bar (Pointer Events, no react-rnd!) */}
      <div
        onPointerDown={(e) => beginPointerGesture(e, "move")}
        onPointerMove={onPointerMove}
        onPointerUp={endPointerGesture}
        className="flex h-11 shrink-0 items-center justify-between border-b border-indigo-100 bg-gradient-to-r from-indigo-600 via-violet-600 to-cyan-600 px-3 text-white select-none cursor-grab active:cursor-grabbing"
      >
        <div className="flex items-center gap-2 min-w-0">
          <GripHorizontal className="h-4 w-4 opacity-75 shrink-0" />
          <span className="text-xs font-bold truncate">AI Lab Assistant Window</span>
        </div>

        <div
          className="flex items-center gap-1"
          onPointerDown={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            onClick={() => persistGeo({ ...geo, dock: "dock-left", minimized: false })}
            title="Dock Left"
            className={`rounded p-1 hover:bg-white/20 cursor-pointer ${
              geo.dock === "dock-left" ? "bg-white/25" : ""
            }`}
          >
            <PanelLeft className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() =>
              persistGeo({
                ...geo,
                dock: "floating",
                x: Math.max(24, window.innerWidth - geo.w - 40),
                y: 68,
                minimized: false,
              })
            }
            title="Float Window"
            className={`rounded p-1 hover:bg-white/20 cursor-pointer ${
              geo.dock === "floating" ? "bg-white/25" : ""
            }`}
          >
            <PictureInPicture2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => persistGeo({ ...geo, dock: "dock-right", minimized: false })}
            title="Dock Right"
            className={`rounded p-1 hover:bg-white/20 cursor-pointer ${
              geo.dock === "dock-right" ? "bg-white/25" : ""
            }`}
          >
            <PanelRight className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => persistGeo({ ...geo, minimized: !geo.minimized })}
            title={geo.minimized ? "Expand" : "Minimize"}
            className="rounded p-1 hover:bg-white/20 cursor-pointer"
          >
            {geo.minimized ? (
              <Maximize2 className="h-3.5 w-3.5" />
            ) : (
              <Minimize2 className="h-3.5 w-3.5" />
            )}
          </button>
          <button
            type="button"
            onClick={onClose}
            title="Close Window"
            className="rounded p-1 hover:bg-rose-500/70 cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {!geo.minimized && (
        <>
          {/* Mode Switch Tabs: Workspace Code/SQL Chat vs Adaptive Tutor */}
          <div className="grid grid-cols-2 border-b border-slate-200 bg-slate-50 text-xs font-medium shrink-0">
            <button
              type="button"
              onClick={() => setActiveTab("ide-chat")}
              className={`flex items-center justify-center gap-1.5 py-2 cursor-pointer border-b-2 transition-colors ${
                activeTab === "ide-chat"
                  ? "border-indigo-600 bg-white text-indigo-700"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              <Bot className="h-3.5 w-3.5" />
              Code &amp; SQL Chat
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("tutor")}
              className={`flex items-center justify-center gap-1.5 py-2 cursor-pointer border-b-2 transition-colors ${
                activeTab === "tutor"
                  ? "border-indigo-600 bg-white text-indigo-700"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              <Compass className="h-3.5 w-3.5" />
              Adaptive Tutor
            </button>
          </div>

          {/* Content Area */}
          <div className="flex-1 overflow-hidden">
            {activeTab === "ide-chat" ? (
              <WorkspaceAIChat
                workspaceId={workspaceId}
                files={files}
                activeFile={activeFile}
                selectionText={selectionText}
                selectionRange={selectionRange}
                terminalStdout={terminalStdout}
                terminalStderr={terminalStderr}
                diagnostics={diagnostics}
                sqlError={sqlError}
                autoFixing={autoFixing}
                onTriggerAutoFix={onTriggerAutoFix}
                onReviewProposedEdit={onReviewProposedEdit}
                onRejectInlineEdit={onRejectInlineEdit}
                messages={chatMessages}
                onMessagesChange={onChatMessagesChange}
              />
            ) : (
              <AdaptiveTutorPanel
                activeCode={activeCode}
                terminalStderr={terminalStderr}
                diagnostics={diagnostics}
                sqlError={sqlError}
              />
            )}
          </div>

          {/* Pointer-Event Resize Handles (Left, Right, Bottom, Bottom-Right Corner) */}
          <div
            onPointerDown={(e) => beginPointerGesture(e, "resize-w")}
            onPointerMove={onPointerMove}
            onPointerUp={endPointerGesture}
            className="absolute top-11 bottom-2 left-0 w-1.5 cursor-ew-resize hover:bg-indigo-400/40"
            title="Resize Width"
          />
          <div
            onPointerDown={(e) => beginPointerGesture(e, "resize-e")}
            onPointerMove={onPointerMove}
            onPointerUp={endPointerGesture}
            className="absolute top-11 bottom-2 right-0 w-1.5 cursor-ew-resize hover:bg-indigo-400/40"
            title="Resize Width"
          />
          {geo.dock === "floating" && (
            <>
              <div
                onPointerDown={(e) => beginPointerGesture(e, "resize-s")}
                onPointerMove={onPointerMove}
                onPointerUp={endPointerGesture}
                className="absolute bottom-0 left-2 right-2 h-1.5 cursor-ns-resize hover:bg-indigo-400/40"
                title="Resize Height"
              />
              <div
                onPointerDown={(e) => beginPointerGesture(e, "resize-se")}
                onPointerMove={onPointerMove}
                onPointerUp={endPointerGesture}
                className="absolute bottom-0 right-0 h-3.5 w-3.5 cursor-nwse-resize bg-indigo-400/50 rounded-tl"
                title="Resize"
              />
            </>
          )}
        </>
      )}
    </aside>
  );
}
