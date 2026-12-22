"use client";

import React, { FormEvent, KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import MarkdownContent from "./components/MarkdownContent";
import {
  AlertIcon,
  ArrowDownIcon,
  CheckIcon,
  ChevronDownIcon,
  CloseIcon,
  CopyIcon,
  FileIcon,
  GlobeIcon,
  MoonIcon,
  PaperclipIcon,
  PlusIcon,
  RefreshIcon,
  SendIcon,
  SidebarIcon,
  SparkIcon,
  SunIcon,
  TrashIcon,
  UserIcon,
} from "./components/Icons";

type SourceItem = {
  id: string;
  type: "web" | "document" | "memory";
  title: string;
  url?: string;
  domain?: string;
  filename?: string;
  page_number?: number | null;
  snippet?: string;
  score?: number;
};

type TraceStep = {
  agent: string;
  action: string;
  status: string;
  detail?: string;
  duration_ms?: number;
};

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  agent?: string;
  routing_reason?: string;
  sources?: SourceItem[];
  warnings?: string[];
  trace?: TraceStep[];
  latency_ms?: number;
  failed?: boolean;
  retryText?: string;
};

type ConversationItem = { id: number; title: string; created_at?: string };
type UserDocument = { id: number; filename: string; file_type: string; chunk_count: number };
type TaskItem = { id: number; description: string; status: string; priority: number };
type MemoryItem = { id: number; category: string; content: string };

const AGENTS = [
  { id: "auto", label: "Auto", description: "Automatically choose the best specialist" },
  { id: "research", label: "Research", description: "Web search and cited answers" },
  { id: "rag", label: "Documents", description: "Grounded Q&A on uploaded files" },
  { id: "data_analyst", label: "Data", description: "Deterministic CSV statistics" },
  { id: "coding", label: "Coding", description: "Code writing and debugging" },
  { id: "browser", label: "Webpage", description: "Read-only public URL summary" },
  { id: "task", label: "Tasks", description: "Manage tasks and plans" },
  { id: "memory", label: "Memory", description: "Save and recall personal notes" },
  { id: "email", label: "Email", description: "Draft and refine emails" },
] as const;

const AGENT_LABEL: Record<string, string> = Object.fromEntries(AGENTS.map((a) => [a.id, a.label]));

const STARTERS = [
  {
    title: "Research a topic",
    prompt: "Search for the latest breakthroughs in open-weight AI models and list sources.",
  },
  {
    title: "ابحث بالعربية",
    prompt: "اشرح الفرق بين RAG والـ Fine-tuning باختصار مع أمثلة عملية.",
  },
  {
    title: "Analyze code or debug",
    prompt: "Help me write a clean async FastAPI endpoint with proper error handling and timeout.",
  },
  {
    title: "نظّم مهامي",
    prompt: "ضيف مهمة أراجع مستندات المشروع وأحدد الخطوات التالية.",
  },
];

const MAX_MESSAGE_CHARS = 12000;

async function readApiResponse<T = any>(res: Response): Promise<T> {
  const raw = await res.text();
  if (!raw.trim()) return {} as T;
  try {
    return JSON.parse(raw) as T;
  } catch {
    const preview = raw.trim().slice(0, 200);
    throw new Error(`Unexpected response from server (HTTP ${res.status}): ${preview}`);
  }
}

function makeId(prefix = "m"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function formatLatency(ms?: number): string {
  if (typeof ms !== "number" || ms <= 0) return "";
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`;
}

export default function Home() {
  const [token, setToken] = useState("");
  const [userEmail, setUserEmail] = useState("");
  const [isGuest, setIsGuest] = useState(true);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sideTab, setSideTab] = useState<"chats" | "docs" | "tasks" | "memory">("chats");

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");

  const [modeMenuOpen, setModeMenuOpen] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState("auto");

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [conversationId, setConversationId] = useState<number | undefined>();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [showJumpBtn, setShowJumpBtn] = useState(false);

  const [documents, setDocuments] = useState<UserDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [documentNotice, setDocumentNotice] = useState<{ text: string; isError?: boolean } | null>(null);

  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [taskDraft, setTaskDraft] = useState("");
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memoryDraft, setMemoryDraft] = useState("");

  const [expandedSources, setExpandedSources] = useState<Record<string, boolean>>({});
  const [expandedTrace, setExpandedTrace] = useState<Record<string, boolean>>({});
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const scrollRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const modeRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);

  // Initialize theme + responsive sidebar state
  useEffect(() => {
    const savedTheme = localStorage.getItem("astra_theme");
    const preferred =
      savedTheme === "dark" || savedTheme === "light"
        ? savedTheme
        : window.matchMedia?.("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light";
    setTheme(preferred);
    document.documentElement.setAttribute("data-theme", preferred);

    if (window.innerWidth <= 860) {
      setSidebarOpen(false);
    }
  }, []);

  function toggleTheme() {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("astra_theme", next);
  }

  // Close mode popover when clicking outside or pressing Escape
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (modeRef.current && !modeRef.current.contains(e.target as Node)) {
        setModeMenuOpen(false);
      }
    }
    function handleKey(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") {
        setModeMenuOpen(false);
        setAuthModalOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  // Auto-grow composer textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [input]);

  const scrollToBottom = useCallback((smooth = true) => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  }, []);

  useEffect(() => {
    if (stickToBottomRef.current) {
      scrollToBottom(messages.length > 1);
    }
  }, [messages, busy, scrollToBottom]);

  function handleChatScroll() {
    const el = scrollRef.current;
    if (!el) return;
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distance < 120;
    stickToBottomRef.current = nearBottom;
    setShowJumpBtn(!nearBottom && messages.length > 0);
  }

  const refreshWorkspace = useCallback(async (accessToken: string) => {
    const headers = { Authorization: "Bearer " + accessToken };
    const [docsRes, tasksRes, memoriesRes, convsRes] = await Promise.all([
      fetch("/api/documents", { headers }),
      fetch("/api/tasks", { headers }),
      fetch("/api/memories", { headers }),
      fetch("/api/conversations", { headers }),
    ]);
    if (docsRes.ok) setDocuments(await readApiResponse(docsRes));
    if (tasksRes.ok) setTasks(await readApiResponse(tasksRes));
    if (memoriesRes.ok) setMemories(await readApiResponse(memoriesRes));
    if (convsRes.ok) setConversations(await readApiResponse(convsRes));
  }, []);

  const createGuestWorkspace = useCallback(async () => {
    const res = await fetch("/api/auth/guest", { method: "POST" });
    const data = await readApiResponse(res);
    if (!res.ok) throw new Error(data.detail || "Could not start a guest session");
    sessionStorage.setItem("astra_guest_token", data.access_token);
    setToken(data.access_token);
    setUserEmail("Guest workspace");
    setIsGuest(true);
    setConversationId(undefined);
    setMessages([]);
    await refreshWorkspace(data.access_token);
  }, [refreshWorkspace]);

  useEffect(() => {
    let active = true;
    async function boot() {
      try {
        const savedToken = sessionStorage.getItem("astra_guest_token");
        if (savedToken) {
          const check = await fetch("/api/auth/me", {
            headers: { Authorization: "Bearer " + savedToken },
          });
          if (check.ok) {
            const me = await readApiResponse(check);
            if (!active) return;
            setToken(savedToken);
            setUserEmail(me.is_guest ? "Guest workspace" : me.email);
            setIsGuest(Boolean(me.is_guest));
            await refreshWorkspace(savedToken);
            return;
          }
          sessionStorage.removeItem("astra_guest_token");
        }
        const res = await fetch("/api/auth/guest", { method: "POST" });
        const data = await readApiResponse(res);
        if (!res.ok) throw new Error(data.detail || "Could not start a guest session");
        if (!active) return;
        sessionStorage.setItem("astra_guest_token", data.access_token);
        setToken(data.access_token);
        setUserEmail("Guest workspace");
        setIsGuest(true);
        await refreshWorkspace(data.access_token);
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Could not connect to Astra AI.");
        }
      }
    }
    boot();
    return () => {
      active = false;
    };
  }, [refreshWorkspace]);

  async function authenticate(e: FormEvent) {
    e.preventDefault();
    setAuthError("");
    setAuthBusy(true);
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await readApiResponse(res);
      if (!res.ok) {
        throw new Error(
          data.detail || (authMode === "register" ? "Could not create account" : "Invalid email or password"),
        );
      }
      sessionStorage.setItem("astra_guest_token", data.access_token);
      setToken(data.access_token);
      setUserEmail(email.trim().toLowerCase());
      setIsGuest(false);
      setConversationId(undefined);
      setMessages([]);
      setPassword("");
      setAuthModalOpen(false);
      await refreshWorkspace(data.access_token);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setAuthBusy(false);
    }
  }

  async function switchToGuest() {
    setAuthBusy(true);
    setAuthError("");
    try {
      await createGuestWorkspace();
      setAuthModalOpen(false);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not reset guest session");
    } finally {
      setAuthBusy(false);
    }
  }

  async function openConversation(id: number) {
    if (!token) return;
    setError("");
    try {
      const res = await fetch(`/api/conversations/${id}/messages`, {
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<Array<{ role: "user" | "assistant"; content: string }>>(res);
      if (!res.ok) throw new Error((data as any).detail || "Could not load conversation");
      setConversationId(id);
      setMessages(
        data.map((m) => ({
          id: makeId("hist"),
          role: m.role,
          content: m.content,
        })),
      );
      stickToBottomRef.current = true;
      if (window.innerWidth <= 860) setSidebarOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load conversation");
    }
  }

  async function removeConversation(id: number) {
    if (!token) return;
    try {
      const res = await fetch(`/api/conversations/${id}`, {
        method: "DELETE",
        headers: { Authorization: "Bearer " + token },
      });
      if (!res.ok) return;
      setConversations((items) => items.filter((item) => item.id !== id));
      if (conversationId === id) {
        setConversationId(undefined);
        setMessages([]);
      }
    } catch {
      setError("Could not delete conversation.");
    }
  }

  function startNewChat() {
    setConversationId(undefined);
    setMessages([]);
    setError("");
    setSelectedAgent("auto");
    if (window.innerWidth <= 860) setSidebarOpen(false);
    textareaRef.current?.focus();
  }

  async function handleFileUpload(file: File) {
    if (!token) return;
    if (file.size > 10 * 1024 * 1024) {
      setDocumentNotice({ text: "File is larger than 10 MB.", isError: true });
      setSideTab("docs");
      setSidebarOpen(true);
      return;
    }
    const form = new FormData();
    form.append("file", file);
    setUploading(true);
    setDocumentNotice(null);
    setSideTab("docs");
    if (window.innerWidth > 860) setSidebarOpen(true);

    try {
      const res = await fetch("/api/documents", {
        method: "POST",
        headers: { Authorization: "Bearer " + token },
        body: form,
      });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      setDocuments((items) => [
        { id: data.id, filename: data.filename, file_type: data.file_type, chunk_count: data.chunk_count },
        ...items,
      ]);
      // Keep Auto mode active; automatic RAG will match relevant excerpts seamlessly.
      setDocumentNotice({ text: `Indexed "${data.filename}" (${data.chunk_count} chunks). Ready in Auto mode.` });
    } catch (err) {
      setDocumentNotice({
        text: err instanceof Error ? err.message : "Could not upload document.",
        isError: true,
      });
    } finally {
      setUploading(false);
    }
  }

  function onFileInputChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) void handleFileUpload(file);
    e.target.value = "";
  }

  async function removeDocument(id: number) {
    const res = await fetch("/api/documents/" + id, {
      method: "DELETE",
      headers: { Authorization: "Bearer " + token },
    });
    if (res.ok) {
      setDocuments((items) => items.filter((item) => item.id !== id));
    } else {
      setDocumentNotice({ text: "Could not delete file.", isError: true });
    }
  }

  async function addTask(e: FormEvent) {
    e.preventDefault();
    if (!taskDraft.trim() || !token) return;
    const res = await fetch("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ description: taskDraft.trim(), priority: 3 }),
    });
    const data = await readApiResponse(res);
    if (res.ok) {
      setTasks((items) => [data, ...items]);
      setTaskDraft("");
    } else {
      setError(data.detail || "Could not create task");
    }
  }

  async function completeTask(id: number) {
    const res = await fetch("/api/tasks/" + id + "/complete", {
      method: "PATCH",
      headers: { Authorization: "Bearer " + token },
    });
    if (res.ok) {
      setTasks((items) => items.map((item) => (item.id === id ? { ...item, status: "completed" } : item)));
    }
  }

  async function addMemory(e: FormEvent) {
    e.preventDefault();
    if (!memoryDraft.trim() || !token) return;
    const res = await fetch("/api/memories", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ category: "general", content: memoryDraft.trim() }),
    });
    const data = await readApiResponse(res);
    if (res.ok) {
      setMemories((items) => [data, ...items]);
      setMemoryDraft("");
    } else {
      setError(data.detail || "Could not save memory");
    }
  }

  async function removeMemory(id: number) {
    const res = await fetch("/api/memories/" + id, {
      method: "DELETE",
      headers: { Authorization: "Bearer " + token },
    });
    if (res.ok) setMemories((items) => items.filter((item) => item.id !== id));
  }

  async function sendMessage(rawText: string, replaceFailedId?: string) {
    const text = rawText.trim();
    if (!text || busy || !token) return;
    setError("");
    setBusy(true);
    stickToBottomRef.current = true;

    const userMsgId = replaceFailedId ?? makeId("u");
    if (!replaceFailedId) {
      setInput("");
      setMessages((prev) => [...prev, { id: userMsgId, role: "user", content: text }]);
    } else {
      setMessages((prev) =>
        prev.map((m) => (m.id === replaceFailedId ? { ...m, failed: false, retryText: undefined } : m)),
      );
    }

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({
          message: text,
          conversation_id: conversationId,
          selected_agent: selectedAgent,
        }),
      });
      const data = await readApiResponse(res);
      if (res.status === 401) {
        sessionStorage.removeItem("astra_guest_token");
        throw new Error("Your session expired. Please refresh or sign in again.");
      }
      if (!res.ok) {
        throw new Error(data.detail || "Could not complete your request. Please try again.");
      }

      const nextConvId = data.conversation_id as number;
      if (!conversationId && nextConvId) {
        setConversationId(nextConvId);
        setConversations((prev) => [
          { id: nextConvId, title: text.slice(0, 80) },
          ...prev.filter((c) => c.id !== nextConvId),
        ]);
      }

      setMessages((prev) => [
        ...prev,
        {
          id: makeId("a"),
          role: "assistant",
          content: data.response,
          agent: data.agent,
          routing_reason: data.routing_reason,
          sources: Array.isArray(data.sources) ? data.sources : [],
          warnings: Array.isArray(data.warnings) ? data.warnings : [],
          trace: Array.isArray(data.trace) ? data.trace : [],
          latency_ms: data.latency_ms,
        },
      ]);

      // Refresh Tasks / Memories smoothly if a native action modified them
      if (data.agent === "task" || data.agent === "memory") {
        void refreshWorkspace(token);
      }
    } catch (err) {
      const detail = err instanceof Error ? err.message : "Something went wrong. Please try again.";
      setError(detail);
      setMessages((prev) =>
        prev.map((m) => (m.id === userMsgId ? { ...m, failed: true, retryText: text } : m)),
      );
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void sendMessage(input);
  }

  function handleComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(input);
    }
  }

  async function copyAssistantMessage(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMsgId(id);
      setTimeout(() => setCopiedMsgId(null), 1800);
    } catch {
      // Ignore clipboard failures in restricted environments.
    }
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFileUpload(file);
  }

  const activeConv = conversations.find((c) => c.id === conversationId);
  const pendingTasks = tasks.filter((t) => t.status !== "completed").length;
  const activeAgentObj = AGENTS.find((a) => a.id === selectedAgent) ?? AGENTS[0];

  return (
    <div className="app-shell">
      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Sidebar */}
      <aside className={`sidebar ${sidebarOpen ? "" : "collapsed"}`} aria-label="Workspace sidebar">
        <div className="sidebar-top">
          <div className="brand">
            <span className="brand-mark">
              <SparkIcon size={15} />
            </span>
            <span>Astra AI</span>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setSidebarOpen(false)}
            aria-label="Hide sidebar"
            title="Hide sidebar"
          >
            <SidebarIcon size={17} />
          </button>
        </div>

        <button type="button" className="new-chat-btn" onClick={startNewChat}>
          <PlusIcon size={15} />
          <span>New chat</span>
        </button>

        <div className="side-tabs" role="tablist" aria-label="Workspace sections">
          <button
            type="button"
            role="tab"
            aria-selected={sideTab === "chats"}
            className={`side-tab ${sideTab === "chats" ? "active" : ""}`}
            onClick={() => setSideTab("chats")}
          >
            Chats
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sideTab === "docs"}
            className={`side-tab ${sideTab === "docs" ? "active" : ""}`}
            onClick={() => setSideTab("docs")}
          >
            Docs{documents.length > 0 && <span className="tab-count">{documents.length}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sideTab === "tasks"}
            className={`side-tab ${sideTab === "tasks" ? "active" : ""}`}
            onClick={() => setSideTab("tasks")}
          >
            Tasks{pendingTasks > 0 && <span className="tab-count">{pendingTasks}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sideTab === "memory"}
            className={`side-tab ${sideTab === "memory" ? "active" : ""}`}
            onClick={() => setSideTab("memory")}
          >
            Memory{memories.length > 0 && <span className="tab-count">{memories.length}</span>}
          </button>
        </div>

        <div className="side-body">
          {sideTab === "chats" && (
            <>
              {conversations.length === 0 ? (
                <p className="side-empty">Your conversations will appear here.</p>
              ) : (
                <ul className="item-list">
                  {conversations.map((conv) => (
                    <li
                      key={conv.id}
                      className={`conv-item ${conversationId === conv.id ? "active" : ""}`}
                    >
                      <button
                        type="button"
                        className="conv-select"
                        onClick={() => void openConversation(conv.id)}
                        title={conv.title}
                      >
                        {conv.title}
                      </button>
                      <button
                        type="button"
                        className="row-icon-btn"
                        onClick={() => void removeConversation(conv.id)}
                        aria-label={`Delete conversation ${conv.title}`}
                        title="Delete chat"
                      >
                        <TrashIcon size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          {sideTab === "docs" && (
            <>
              <label className="side-upload">
                <PaperclipIcon size={14} />
                <span>{uploading ? "Indexing file…" : "Upload PDF, DOCX, TXT, CSV"}</span>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.csv,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={onFileInputChange}
                  disabled={uploading || !token}
                />
              </label>
              {documents.length > 0 && (
                <button
                  type="button"
                  className="side-action-btn"
                  onClick={() => {
                    setSelectedAgent("auto");
                    setInput("Summarize my uploaded documents and list the key points with sources.");
                    textareaRef.current?.focus();
                  }}
                >
                  Summarize uploaded documents
                </button>
              )}
              {documentNotice && (
                <div className={`side-notice ${documentNotice.isError ? "error" : ""}`} dir="auto">
                  {documentNotice.text}
                </div>
              )}
              <p className="side-hint">
                Up to 10 MB per file. Astra automatically searches your files in Auto mode. Scanned PDFs need OCR first.
              </p>
              {documents.length === 0 ? (
                <p className="side-empty">No files uploaded yet.</p>
              ) : (
                <ul className="item-list">
                  {documents.map((doc) => (
                    <li key={doc.id} className="doc-card">
                      <FileIcon size={15} />
                      <div className="doc-card-meta">
                        <span className="doc-card-name" title={doc.filename}>
                          {doc.filename}
                        </span>
                        <span className="doc-card-sub">
                          {doc.file_type.toUpperCase()} · {doc.chunk_count} chunks
                        </span>
                      </div>
                      <button
                        type="button"
                        className="row-icon-btn"
                        onClick={() => void removeDocument(doc.id)}
                        aria-label={`Delete ${doc.filename}`}
                        title="Delete file"
                      >
                        <TrashIcon size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          {sideTab === "tasks" && (
            <>
              <form className="side-form" onSubmit={addTask}>
                <input
                  value={taskDraft}
                  onChange={(e) => setTaskDraft(e.target.value)}
                  placeholder="Add a task…"
                  aria-label="New task"
                />
                <button type="submit" disabled={!taskDraft.trim() || !token}>
                  Add
                </button>
              </form>
              {tasks.length === 0 ? (
                <p className="side-empty">No tasks yet. Add one here or ask Astra in chat.</p>
              ) : (
                <ul className="item-list">
                  {tasks.map((task) => {
                    const done = task.status === "completed";
                    return (
                      <li key={task.id} className="task-card">
                        <button
                          type="button"
                          className={`task-check ${done ? "done" : ""}`}
                          onClick={() => void completeTask(task.id)}
                          disabled={done}
                          aria-label={`Complete task ${task.id}`}
                        >
                          {done && <CheckIcon size={12} />}
                        </button>
                        <span className={`task-text ${done ? "done" : ""}`}>
                          {task.description}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </>
          )}

          {sideTab === "memory" && (
            <>
              <form className="side-form" onSubmit={addMemory}>
                <input
                  value={memoryDraft}
                  onChange={(e) => setMemoryDraft(e.target.value)}
                  placeholder="Save a note or fact…"
                  aria-label="New memory"
                />
                <button type="submit" disabled={!memoryDraft.trim() || !token}>
                  Save
                </button>
              </form>
              <p className="side-hint">
                Saved memories are shared privately across Astra agents to personalize relevant answers.
              </p>
              {memories.length === 0 ? (
                <p className="side-empty">Nothing saved yet.</p>
              ) : (
                <ul className="item-list">
                  {memories.map((memory) => (
                    <li key={memory.id} className="mem-card">
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <span className="mem-cat">{memory.category}</span>
                        <div className="mem-text">{memory.content}</div>
                      </div>
                      <button
                        type="button"
                        className="row-icon-btn"
                        onClick={() => void removeMemory(memory.id)}
                        aria-label={`Delete memory ${memory.id}`}
                        title="Delete memory"
                      >
                        <TrashIcon size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>

        <div className="sidebar-footer">
          <button
            type="button"
            className="account-btn"
            onClick={() => {
              setAuthError("");
              setAuthModalOpen(true);
            }}
          >
            <span className="account-avatar">
              <UserIcon size={14} />
            </span>
            <span className="account-meta">
              <span className="account-name">{userEmail || "Connecting…"}</span>
              <span className="account-sub">
                {isGuest ? "Sign in or save account" : "Workspace account"}
              </span>
            </span>
          </button>
        </div>
      </aside>

      {/* Main Chat Pane */}
      <main
        className={`main-pane ${dragOver ? "drag-over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget === e.target) setDragOver(false);
        }}
        onDrop={handleDrop}
      >
        <header className="topbar">
          <div className="topbar-left">
            {!sidebarOpen && (
              <button
                type="button"
                className="icon-btn"
                onClick={() => setSidebarOpen(true)}
                aria-label="Open sidebar"
                title="Open sidebar"
              >
                <SidebarIcon size={17} />
              </button>
            )}
            <span className="topbar-title" title={activeConv?.title || "New chat"}>
              {activeConv?.title || "Astra AI"}
            </span>
          </div>

          <div className="topbar-right">
            <div className="mode-wrap" ref={modeRef}>
              <button
                type="button"
                className={`mode-pill ${selectedAgent !== "auto" ? "manual" : ""}`}
                onClick={() => setModeMenuOpen((v) => !v)}
                aria-expanded={modeMenuOpen}
                aria-haspopup="menu"
                title="Automatic agent routing (click to override)"
              >
                <span className="mode-dot" />
                <span>{selectedAgent === "auto" ? "Auto" : activeAgentObj.label}</span>
                <ChevronDownIcon size={13} />
              </button>

              {modeMenuOpen && (
                <div className="mode-popover" role="menu">
                  <div className="mode-popover-title">Routing mode</div>
                  {AGENTS.map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      role="menuitem"
                      className={`mode-option ${selectedAgent === a.id ? "active" : ""}`}
                      onClick={() => {
                        setSelectedAgent(a.id);
                        setModeMenuOpen(false);
                      }}
                    >
                      <strong>{a.label}</strong>
                      <span>{a.description}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <button
              type="button"
              className="icon-btn"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
            >
              {theme === "light" ? <MoonIcon size={16} /> : <SunIcon size={16} />}
            </button>
          </div>
        </header>

        {error && (
          <div className="banner-error" role="alert">
            <AlertIcon size={15} />
            <span>{error}</span>
            <button
              type="button"
              className="banner-close"
              onClick={() => setError("")}
              aria-label="Dismiss error"
            >
              <CloseIcon size={15} />
            </button>
          </div>
        )}

        {!token ? (
          <div className="connecting-screen">
            <div className="typing-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
            <p>{error ? "Unable to reach Astra API." : "Preparing your private workspace…"}</p>
          </div>
        ) : (
          <>
            <div className="chat-scroll" ref={scrollRef} onScroll={handleChatScroll}>
              <div className="chat-column">
                {messages.length === 0 ? (
                  <section className="empty-state">
                    <div className="empty-mark">
                      <SparkIcon size={20} />
                    </div>
                    <h1>How can I help today?</h1>
                    <p>
                      Ask anything in English or Arabic. Astra automatically routes your request to
                      research, your documents, CSV analysis, coding, webpage reading, tasks, or memory.
                    </p>
                    <div className="starter-grid">
                      {STARTERS.map((s) => (
                        <button
                          key={s.title}
                          type="button"
                          className="starter-card"
                          onClick={() => void sendMessage(s.prompt)}
                        >
                          <strong dir="auto">{s.title}</strong>
                          <span>{s.prompt}</span>
                        </button>
                      ))}
                    </div>
                  </section>
                ) : (
                  messages.map((m) =>
                    m.role === "user" ? (
                      <div key={m.id} className="msg-row user">
                        <div className="msg-user-bubble">{m.content}</div>
                        {m.failed && m.retryText && (
                          <div className="retry-row">
                            <span>Failed to send</span>
                            <button
                              type="button"
                              className="retry-btn"
                              onClick={() => void sendMessage(m.retryText!, m.id)}
                              disabled={busy}
                            >
                              <RefreshIcon size={12} />
                              <span>Retry</span>
                            </button>
                          </div>
                        )}
                      </div>
                    ) : (
                      <div key={m.id} className="msg-row assistant">
                        <div className="msg-assistant-wrap">
                          <span className="assistant-avatar" aria-hidden="true">
                            <SparkIcon size={14} />
                          </span>
                          <div className="assistant-content">
                            <MarkdownContent content={m.content} />

                            {m.warnings && m.warnings.length > 0 && (
                              <div className="msg-warning" role="status">
                                <AlertIcon size={14} />
                                <span>{m.warnings.join(" ")}</span>
                              </div>
                            )}

                            <div className="msg-meta">
                              {m.agent && (
                                <span
                                  className="meta-chip"
                                  title={m.routing_reason || `Handled by ${m.agent}`}
                                >
                                  {AGENT_LABEL[m.agent] || m.agent}
                                </span>
                              )}
                              {m.latency_ms ? <span>{formatLatency(m.latency_ms)}</span> : null}

                              <button
                                type="button"
                                className="meta-btn"
                                onClick={() => void copyAssistantMessage(m.id, m.content)}
                                aria-label="Copy response"
                              >
                                {copiedMsgId === m.id ? <CheckIcon size={13} /> : <CopyIcon size={13} />}
                                <span>{copiedMsgId === m.id ? "Copied" : "Copy"}</span>
                              </button>

                              {m.sources && m.sources.length > 0 && (
                                <button
                                  type="button"
                                  className="meta-btn"
                                  onClick={() =>
                                    setExpandedSources((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                                  }
                                  aria-expanded={Boolean(expandedSources[m.id])}
                                >
                                  <FileIcon size={13} />
                                  <span>{m.sources.length} source{m.sources.length === 1 ? "" : "s"}</span>
                                </button>
                              )}

                              {m.trace && m.trace.length > 0 && (
                                <button
                                  type="button"
                                  className="meta-btn"
                                  onClick={() =>
                                    setExpandedTrace((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                                  }
                                  aria-expanded={Boolean(expandedTrace[m.id])}
                                >
                                  <span>Steps ({m.trace.length})</span>
                                </button>
                              )}
                            </div>

                            {m.sources && m.sources.length > 0 && expandedSources[m.id] && (
                              <div className="sources-panel">
                                {m.sources.map((src) => (
                                  <div key={src.id} className="source-item">
                                    <div className="source-head">
                                      {src.type === "web" ? (
                                        <GlobeIcon size={13} />
                                      ) : (
                                        <FileIcon size={13} />
                                      )}
                                      {src.url ? (
                                        <a href={src.url} target="_blank" rel="noopener noreferrer">
                                          {src.title}
                                        </a>
                                      ) : (
                                        <span>{src.title}</span>
                                      )}
                                    </div>
                                    {src.domain && <span className="source-domain">{src.domain}</span>}
                                    {src.snippet && <p className="source-snippet">{src.snippet}</p>}
                                  </div>
                                ))}
                              </div>
                            )}

                            {m.trace && m.trace.length > 0 && expandedTrace[m.id] && (
                              <div className="trace-panel">
                                {m.trace.map((step, idx) => (
                                  <div key={idx} className="trace-row">
                                    <span>
                                      <strong>{AGENT_LABEL[step.agent] || step.agent}</strong> · {step.detail || step.action}
                                    </span>
                                    <span>{formatLatency(step.duration_ms)}</span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    ),
                  )
                )}

                {busy && (
                  <div className="msg-row assistant">
                    <div className="msg-assistant-wrap">
                      <span className="assistant-avatar" aria-hidden="true">
                        <SparkIcon size={14} />
                      </span>
                      <div className="assistant-content">
                        <div className="typing-dots" aria-label="Astra is thinking">
                          <span />
                          <span />
                          <span />
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {showJumpBtn && (
              <button
                type="button"
                className="jump-btn"
                onClick={() => {
                  stickToBottomRef.current = true;
                  scrollToBottom(true);
                }}
              >
                <ArrowDownIcon size={13} />
                <span>Latest</span>
              </button>
            )}

            <div className="composer-area">
              <form className="composer-wrap" onSubmit={handleSubmit}>
                <div className="composer-box">
                  <label className="attach-btn" title="Upload PDF, DOCX, TXT, or CSV">
                    <PaperclipIcon size={17} />
                    <input
                      type="file"
                      accept=".pdf,.docx,.txt,.csv,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                      onChange={onFileInputChange}
                      disabled={uploading || !token}
                      aria-label="Attach document"
                    />
                  </label>
                  <textarea
                    ref={textareaRef}
                    rows={1}
                    maxLength={MAX_MESSAGE_CHARS}
                    className="composer-textarea"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={handleComposerKeyDown}
                    placeholder="Message Astra in English or Arabic…"
                    aria-label="Message Astra"
                  />
                  <button
                    type="submit"
                    className="send-btn"
                    disabled={busy || !input.trim()}
                    aria-label="Send message"
                    title="Send message"
                  >
                    <SendIcon size={16} />
                  </button>
                </div>
                <div className="composer-foot">
                  <span>Astra can make mistakes. Check important details and sources.</span>
                  <span className="kbd-hint">
                    {input.length > 9000
                      ? `${input.length} / ${MAX_MESSAGE_CHARS}`
                      : "Enter to send · Shift+Enter for new line"}
                  </span>
                </div>
              </form>
            </div>
          </>
        )}
      </main>

      {/* Account Modal */}
      {authModalOpen && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="account-modal-title"
          onClick={(e) => {
            if (e.target === e.currentTarget) setAuthModalOpen(false);
          }}
        >
          <div className="modal-card">
            <div className="modal-head">
              <h2 id="account-modal-title">Workspace account</h2>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setAuthModalOpen(false)}
                aria-label="Close account modal"
              >
                <CloseIcon size={16} />
              </button>
            </div>
            <p className="modal-desc">
              {isGuest
                ? "You are currently in a private guest session. Create an account or sign in to keep your chats and files across devices."
                : `Signed in as ${userEmail}.`}
            </p>

            <div className="modal-tabs" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "login"}
                className={`modal-tab ${authMode === "login" ? "active" : ""}`}
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "register"}
                className={`modal-tab ${authMode === "register" ? "active" : ""}`}
                onClick={() => {
                  setAuthMode("register");
                  setAuthError("");
                }}
              >
                Create account
              </button>
            </div>

            <form className="modal-form" onSubmit={authenticate}>
              <label>
                Email
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </label>
              <label>
                Password
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={authMode === "register" ? "At least 10 characters" : "Your password"}
                  minLength={authMode === "register" ? 10 : 1}
                  required
                />
              </label>
              {authError && (
                <div className="side-notice error" role="alert">
                  {authError}
                </div>
              )}
              <button type="submit" className="modal-submit" disabled={authBusy}>
                {authBusy ? "Please wait…" : authMode === "register" ? "Create account" : "Sign in"}
              </button>
            </form>

            {!isGuest && (
              <button type="button" className="modal-secondary" onClick={() => void switchToGuest()} disabled={authBusy}>
                Switch to new guest session
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
