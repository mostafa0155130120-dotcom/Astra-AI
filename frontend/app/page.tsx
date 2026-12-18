"use client";
import { FormEvent, useEffect, useState } from "react";

type AgentRunSummary = {
  agent?: string;
  agents_used?: string[];
  workflow_trace?: Array<{ agent: string; status: string; attempts?: string; retry_reason?: string }>;
  workflow_status?: string;
  quality_checks?: { peer_review?: { status?: string }; status?: string };
};
type Message = { role: "user" | "assistant"; content: string; run?: AgentRunSummary };
type UserDocument = { id: number; filename: string; file_type: string; chunk_count: number };
type DocumentSearchResult = { document_id: number; filename: string; file_type: string; chunk_id: number; page_number: number | null; structure?: { kind?: string; section?: string | null; row_number?: number | null; columns?: string[] }; snippet: string };
type DocumentChunkPreview = { id: number; page_number: number | null; structure?: { kind?: string; section?: string | null; row_number?: number | null; columns?: string[] }; content: string };
type DocumentPreview = { document_id: number; filename: string; file_type: string; offset: number; limit: number; chunks: DocumentChunkPreview[] };
type TaskItem = { id: number; description: string; status: string; priority: number };
type MemoryItem = { id: number; category: string; content: string };
type GmailStatus = { connected: boolean; email: string | null; read_only?: boolean; needs_reconnect?: boolean };
type BrowserSession = { session_id: number; status: string; allowed_domains: string[]; can_execute: boolean; created_at?: string; closed_at?: string | null };
type BrowserActionKind = "navigate" | "snapshot" | "click" | "fill" | "select_option" | "press" | "scroll";
type BrowserActionDraft = { kind: BrowserActionKind; url?: string; selector?: string; value?: string };
type BrowserApprovalItem = { approval_id: number; status: "pending" | "approved" | "rejected"; action: BrowserActionDraft };
type BrowserRunResult = { provider: string; provider_session_id: string; status: string; actions: Array<{ kind: string; status: string; verified: boolean; origin: string | null; title: string | null; snapshot: string | null; note: string }>; note: string };
type BrowserCookiePolicy = "reject_optional" | "accept_all" | "ask";
type BrowserPlanResponse = { explanation: string; actions: BrowserActionDraft[]; requires_approval_indexes: number[]; auto_execution: false };
type GmailMessage = { id: string; thread_id: string | null; from: string; to: string; subject: string; date: string; snippet: string };
type GmailMessageDetail = GmailMessage & { body: string; account: string };
type ToolExecution = { id: number; tool: string; operation: string; status: string; verified: boolean; attempts: number; details: Record<string, string | number | boolean | null>; created_at: string };
type ToolExecutionHistory = { run_id: number; status: string; tool_executions: ToolExecution[] };
type RunDocumentRetrievalDetail = { chunk_id: number | null; page_number: number | null; parent_chunk_ids?: number[]; parent_page_numbers?: number[]; structure?: { kind?: string; section?: string | null; row_number?: number | null; columns?: string[] }; retrieval_score: number; rerank_score: number; retrieval_method: string; retrieval_reason: string; score_components: { bm25?: number; tfidf_cosine?: number; dense_cosine?: number; query_term_coverage?: number; exact_phrase_match?: boolean } };
type RunDocumentSource = { document_id: number | null; filename: string; file_type: string; page_numbers: number[]; chunk_count: number; context_chunk_count?: number; retrieval_details?: RunDocumentRetrievalDetail[]; created_at: string };
type RunDocumentSources = { run_id: number; documents: RunDocumentSource[] };
type ConversationRun = { run_id: number; agent: string; status: string; created_at: string; agents_used?: string[]; workflow_trace?: AgentRunSummary["workflow_trace"]; workflow_status?: string; quality_checks?: AgentRunSummary["quality_checks"] };
type ConversationItem = { id: number; title: string; created_at: string };


async function readApiResponse<T = any>(res: Response): Promise<T> {
  const raw = await res.text();
  try {
    return JSON.parse(raw) as T;
  } catch {
    const preview = raw.trim().slice(0, 240);
    throw new Error(
      `API returned a non-JSON response (HTTP ${res.status}): ${preview || "empty response"}`
    );
  }
}

export default function Home() {
  const [activeView,setActiveView] = useState<"assistant"|"agents"|"files"|"tasks"|"browser"|"integrations">("assistant");
  const [authOpen,setAuthOpen] = useState(false);
  const [token,setToken] = useState("");
  const [email,setEmail] = useState("");
  const [password,setPassword] = useState("");
  const [authMode,setAuthMode] = useState<"login"|"register">("register");
  const [authNotice,setAuthNotice] = useState("");
  const [resetNotice,setResetNotice] = useState("");
  const [messages,setMessages] = useState<Message[]>([]);
  const [input,setInput] = useState("");
  const [busy,setBusy] = useState(false);
  // Astra routes every chat through the coordinator; specialists are selected from intent.
  const orchestrate = true;
  const [error,setError] = useState("");
  const [conversationId,setConversationId] = useState<number|undefined>();
  const [toolHistory,setToolHistory] = useState<ToolExecutionHistory | null>(null);
  const [toolHistoryNotice,setToolHistoryNotice] = useState("");
  const [runDocumentSources,setRunDocumentSources] = useState<RunDocumentSource[]>([]);
  const [conversationRuns,setConversationRuns] = useState<ConversationRun[]>([]);
  const [selectedRunId,setSelectedRunId] = useState<number | undefined>();
  const [conversations,setConversations] = useState<ConversationItem[]>([]);
  const [loadingConversationId,setLoadingConversationId] = useState<number | null>(null);
  const [conversationNotice,setConversationNotice] = useState("");
  const [conversationSearch,setConversationSearch] = useState("");
  const [editingConversationId,setEditingConversationId] = useState<number | null>(null);
  const [editingConversationTitle,setEditingConversationTitle] = useState("");
  const [savingConversation,setSavingConversation] = useState(false);
  const [documents,setDocuments] = useState<UserDocument[]>([]);
  const [uploading,setUploading] = useState(false);
  const [embeddingBackfillBusy,setEmbeddingBackfillBusy] = useState(false);
  const [documentNotice,setDocumentNotice] = useState("");
  const [documentSearch,setDocumentSearch] = useState("");
  const [documentSearchBusy,setDocumentSearchBusy] = useState(false);
  const [documentSearchResults,setDocumentSearchResults] = useState<DocumentSearchResult[]>([]);
  const [documentPreview,setDocumentPreview] = useState<DocumentPreview | null>(null);
  const [documentPreviewBusy,setDocumentPreviewBusy] = useState(false);
  const [tasks,setTasks] = useState<TaskItem[]>([]);
  const [taskDraft,setTaskDraft] = useState("");
  const [memories,setMemories] = useState<MemoryItem[]>([]);
  const [memoryDraft,setMemoryDraft] = useState("");
  const [gmailStatus,setGmailStatus] = useState<GmailStatus>({connected:false,email:null});
  const [gmailBusy,setGmailBusy] = useState(false);
  const [gmailNotice,setGmailNotice] = useState("");
  const [gmailQuery,setGmailQuery] = useState("in:inbox newer_than:14d");
  const [gmailMessages,setGmailMessages] = useState<GmailMessage[]>([]);
  const [gmailSelectedMessage,setGmailSelectedMessage] = useState<GmailMessageDetail | null>(null);
  const [browserSessions,setBrowserSessions] = useState<BrowserSession[]>([]);
  const [browserDomains,setBrowserDomains] = useState("");
  const [browserBusy,setBrowserBusy] = useState(false);
  const [browserNotice,setBrowserNotice] = useState("");
  const [browserSelectedSessionId,setBrowserSelectedSessionId] = useState<number | "">("");
  const [browserCookiePolicy,setBrowserCookiePolicy] = useState<BrowserCookiePolicy>("reject_optional");
  const [browserPlanInstruction,setBrowserPlanInstruction] = useState("");
  const [browserPlan,setBrowserPlan] = useState<BrowserActionDraft[]>([{kind:"navigate",url:"https://example.com"}]);
  const [browserApprovals,setBrowserApprovals] = useState<Record<number,BrowserApprovalItem>>({});
  const [browserRunResult,setBrowserRunResult] = useState<BrowserRunResult | null>(null);

  async function refreshConversations(accessToken: string, query = conversationSearch) {
    try {
      const url = "/api/conversations" + (query.trim() ? "?q=" + encodeURIComponent(query.trim()) : "");
      const res = await fetch(url, {
        headers: { Authorization: "Bearer " + accessToken },
      });
      if (!res.ok) throw new Error("Could not load conversations");
      setConversations(await readApiResponse<ConversationItem[]>(res));
      setConversationNotice("");
    } catch {
      setConversationNotice("تعذر تحميل المحادثات السابقة.");
    }
  }

  async function refreshWorkspace(accessToken: string) {
    const headers = { Authorization: "Bearer " + accessToken };
    const [docsRes, tasksRes, memoriesRes, gmailRes, browserRes] = await Promise.all([
      fetch("/api/documents", { headers }),
      fetch("/api/tasks", { headers }),
      fetch("/api/memories", { headers }),
      fetch("/api/integrations/gmail/status", { headers }),
      fetch("/api/browser/sessions", { headers }),
    ]);
    if (docsRes.ok) setDocuments(await readApiResponse(docsRes));
    if (tasksRes.ok) setTasks(await readApiResponse(tasksRes));
    if (memoriesRes.ok) setMemories(await readApiResponse(memoriesRes));
    if (gmailRes.ok) setGmailStatus(await readApiResponse<GmailStatus>(gmailRes));
    if (browserRes.ok) setBrowserSessions(await readApiResponse<BrowserSession[]>(browserRes));
  }

  useEffect(() => {
    let active = true;
    async function startGuestSession() {
      try {
        const savedToken = sessionStorage.getItem("astra_guest_token");
        if (savedToken) {
          const check = await fetch("/api/auth/me", { headers: { Authorization: "Bearer " + savedToken } });
          if (check.ok) {
            const account = await check.json().catch(() => null);
            if (account?.email) setEmail(account.email);
            if (!active) return;
            setToken(savedToken);
            if (active) {
              await refreshWorkspace(savedToken);
              await refreshConversations(savedToken);
              await restoreActiveConversation(savedToken);
            }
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
        await refreshWorkspace(data.access_token);
        await refreshConversations(data.access_token);
        await restoreActiveConversation(data.access_token);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not start Astra");
      }
    }
    startGuestSession();
    return () => { active = false; };
  }, []);

  async function connectGmail() {
    if (!token) return;
    setGmailBusy(true); setGmailNotice("");
    try {
      const res = await fetch("/api/integrations/gmail/connect", { method:"POST", headers:{Authorization:"Bearer "+token} });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Gmail integration is not configured on the server yet");
      window.location.href = data.authorization_url;
    } catch (err) {
      setGmailNotice(err instanceof Error ? err.message : "Could not start Gmail connection");
    } finally { setGmailBusy(false); }
  }

  async function disconnectGmail() {
    if (!token || !window.confirm("Disconnect this Gmail account from Astra?")) return;
    setGmailBusy(true);
    try {
      const res = await fetch("/api/integrations/gmail", {method:"DELETE",headers:{Authorization:"Bearer "+token}});
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Could not disconnect Gmail");
      setGmailStatus({connected:false,email:null,read_only:false,needs_reconnect:false}); setGmailNotice("Gmail disconnected.");
    } catch (err) { setGmailNotice(err instanceof Error ? err.message : "Could not disconnect Gmail"); }
    finally { setGmailBusy(false); }
  }


  async function searchGmail(e?: FormEvent) {
    e?.preventDefault();
    if (!token || !gmailStatus.connected) return;
    setGmailBusy(true); setGmailNotice(""); setGmailSelectedMessage(null);
    try {
      const res = await fetch("/api/integrations/gmail/messages?q=" + encodeURIComponent(gmailQuery) + "&limit=10", {
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<{messages:GmailMessage[];detail?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Could not search Gmail");
      setGmailMessages(data.messages || []);
      setGmailNotice((data.messages || []).length ? "Found " + data.messages.length + " messages." : "No matching emails found.");
    } catch (err) {
      setGmailNotice(err instanceof Error ? err.message : "Could not search Gmail");
    } finally { setGmailBusy(false); }
  }

  async function openGmailMessage(messageId: string) {
    if (!token) return;
    setGmailBusy(true); setGmailNotice("");
    try {
      const res = await fetch("/api/integrations/gmail/messages/" + encodeURIComponent(messageId), {
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<GmailMessageDetail & {detail?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Could not open this email");
      setGmailSelectedMessage(data);
    } catch (err) {
      setGmailNotice(err instanceof Error ? err.message : "Could not open this email");
    } finally { setGmailBusy(false); }
  }



  async function saveBrowserSession(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    const domains = browserDomains.split(/[\\s,]+/).map(value => value.trim()).filter(Boolean);
    if (!domains.length) { setBrowserNotice("Add at least one website hostname."); return; }
    setBrowserBusy(true); setBrowserNotice("");
    try {
      const res = await fetch("/api/browser/sessions", {
        method: "POST",
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
        body: JSON.stringify({ allowed_domains: domains }),
      });
      const data = await readApiResponse<BrowserSession & { detail?: string; message?: string }>(res);
      if (!res.ok) throw new Error(data.detail || "Could not save browser settings");
      setBrowserDomains("");
      setBrowserSelectedSessionId(data.session_id);
      setBrowserApprovals({});
      setBrowserRunResult(null);
      setBrowserNotice(data.message || "Browser settings saved.");
      const list = await fetch("/api/browser/sessions", { headers: { Authorization: "Bearer " + token } });
      if (list.ok) setBrowserSessions(await readApiResponse<BrowserSession[]>(list));
    } catch (err) {
      setBrowserNotice(err instanceof Error ? err.message : "Could not save browser settings");
    } finally { setBrowserBusy(false); }
  }

  async function closeBrowserSession(sessionId: number) {
    if (!token) return;
    setBrowserBusy(true); setBrowserNotice("");
    try {
      const res = await fetch("/api/browser/sessions/" + sessionId, {
        method: "DELETE", headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<{ detail?: string; status?: string }>(res);
      if (!res.ok) throw new Error(data.detail || "Could not close browser settings");
      setBrowserSessions(items => items.map(item => item.session_id === sessionId ? { ...item, status: "closed", can_execute: false } : item));
      setBrowserNotice("Browser session settings closed.");
    } catch (err) {
      setBrowserNotice(err instanceof Error ? err.message : "Could not close browser settings");
    } finally { setBrowserBusy(false); }
  }

  function browserActionPayload(action: BrowserActionDraft): BrowserActionDraft {
    return {
      kind: action.kind,
      ...(action.url?.trim() ? {url:action.url.trim()} : {}),
      ...(action.selector?.trim() ? {selector:action.selector.trim()} : {}),
      ...(action.value !== undefined ? {value:action.value} : {}),
    };
  }

  function browserActionNeedsApproval(kind: BrowserActionKind) {
    return ["click","fill","select_option","press"].includes(kind);
  }

  function updateBrowserPlan(index: number, action: BrowserActionDraft) {
    setBrowserPlan(items => items.map((item,i) => i === index ? action : item));
    setBrowserApprovals({});
    setBrowserRunResult(null);
  }

  function addBrowserPlanStep() {
    setBrowserPlan(items => [...items, {kind:"snapshot"}]);
    setBrowserApprovals({});
    setBrowserRunResult(null);
  }

  async function planBrowserTask() {
    if (!token || !browserSelectedSessionId || !browserPlanInstruction.trim()) return;
    setBrowserBusy(true); setBrowserNotice(""); setBrowserApprovals({}); setBrowserRunResult(null);
    try {
      const res = await fetch("/api/browser/plan", {
        method:"POST",
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({session_id:browserSelectedSessionId,instruction:browserPlanInstruction.trim()}),
      });
      const data = await readApiResponse<BrowserPlanResponse & {detail?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Astra could not prepare a browser plan");
      setBrowserPlan(data.actions);
      setBrowserNotice(data.explanation+" Review the steps, then prepare approvals. Nothing has run yet.");
    } catch (err) {
      setBrowserNotice(err instanceof Error ? err.message : "Astra could not prepare a browser plan");
    } finally { setBrowserBusy(false); }
  }

  async function prepareBrowserApprovals() {
    if (!token || !browserSelectedSessionId) {
      setBrowserNotice("Choose an active cloud browser configuration first.");
      return;
    }
    const selected = browserSessions.find(item => item.session_id === browserSelectedSessionId);
    if (!selected?.can_execute) {
      setBrowserNotice("Cloud browser is not configured on the server yet.");
      return;
    }
    setBrowserBusy(true); setBrowserNotice(""); setBrowserRunResult(null);
    try {
      const next: Record<number,BrowserApprovalItem> = {};
      for (let index=0; index<browserPlan.length; index++) {
        const action = browserActionPayload(browserPlan[index]);
        if (!browserActionNeedsApproval(action.kind)) continue;
        const res = await fetch("/api/browser/approvals", {
          method:"POST",
          headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
          body:JSON.stringify({session_id:browserSelectedSessionId,action}),
        });
        const data = await readApiResponse<{approval_id:number;detail?:string}>(res);
        if (!res.ok) throw new Error(data.detail || "Could not prepare browser approval");
        next[index] = {approval_id:data.approval_id,status:"pending",action};
      }
      setBrowserApprovals(next);
      setBrowserNotice(Object.keys(next).length ? "Review and approve each highlighted action before running the plan." : "No state-changing actions need approval. You can run this read-only plan.");
    } catch (err) {
      setBrowserApprovals({});
      setBrowserNotice(err instanceof Error ? err.message : "Could not prepare browser approvals");
    } finally { setBrowserBusy(false); }
  }

  async function decideBrowserApproval(index: number, decision: "approve" | "reject") {
    if (!token) return;
    const item = browserApprovals[index];
    if (!item) return;
    setBrowserBusy(true); setBrowserNotice("");
    try {
      const res = await fetch("/api/browser/approvals/"+item.approval_id+"/"+decision, {
        method:"POST",
        headers:{Authorization:"Bearer "+token,...(decision==="approve"?{"Content-Type":"application/json"}:{})},
        ...(decision==="approve"?{body:JSON.stringify({action:item.action})}:{}),
      });
      const data = await readApiResponse<{detail?:string;status?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Could not update browser approval");
      setBrowserApprovals(current => ({...current,[index]:{...item,status:decision==="approve"?"approved":"rejected"}}));
      setBrowserNotice(decision==="approve" ? "Action approved. It will only run when you execute the complete plan." : "Action rejected. The plan cannot run until you prepare a new approval.");
    } catch (err) {
      setBrowserNotice(err instanceof Error ? err.message : "Could not update browser approval");
    } finally { setBrowserBusy(false); }
  }

  async function executeBrowserPlan() {
    if (!token || !browserSelectedSessionId) return;
    const requiredIndexes = browserPlan.map((action,index)=>browserActionNeedsApproval(action.kind)?index:-1).filter(index=>index>=0);
    if (requiredIndexes.some(index=>browserApprovals[index]?.status!=="approved")) {
      setBrowserNotice("Approve every state-changing action before running this plan.");
      return;
    }
    setBrowserBusy(true); setBrowserNotice(""); setBrowserRunResult(null);
    try {
      const approvals = requiredIndexes.map(action_index=>({action_index,approval_id:browserApprovals[action_index].approval_id}));
      const res = await fetch("/api/browser/runs", {
        method:"POST",
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({
          session_id:browserSelectedSessionId,
          actions:browserPlan.map(browserActionPayload),
          approvals,
          cookie_policy:browserCookiePolicy,
        }),
      });
      const data = await readApiResponse<BrowserRunResult & {detail?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Cloud browser run failed");
      setBrowserRunResult(data);
      setBrowserNotice(data.status==="completed" ? "The cloud browser run completed. Check each receipt and snapshot below." : "The cloud browser run returned without a completed status.");
      setBrowserApprovals({});
    } catch (err) {
      setBrowserApprovals({});
      setBrowserNotice((err instanceof Error ? err.message : "Cloud browser run failed") + " Prepare fresh approvals before retrying.");
    } finally { setBrowserBusy(false); }
  }

  async function requestPasswordReset() {
    setError(""); setAuthNotice(""); setResetNotice("");
    if (!email.trim()) { setError("Enter your email address first."); return; }
    setBusy(true);
    try {
      const res = await fetch("/api/auth/password/forgot", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not request a password reset.");
      setResetNotice(data.message || "If an account exists for that email, reset instructions will be sent.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not request a password reset."); }
    finally { setBusy(false); }
  }
  async function authenticate(e: FormEvent) {
    e.preventDefault();
    // Account creation and sign-in must not depend on a guest session.
    // The guest bootstrap is best-effort; auth endpoints can establish the real session directly.
    setError("");
    setAuthNotice("");
    setBusy(true);
    try {
      const mode = authMode;
      const endpoint = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const data = await readApiResponse<{ access_token?: string; detail?: unknown }>(res);
      if (!res.ok) {
        const detail = typeof data.detail === "string"
          ? data.detail
          : Array.isArray(data.detail)
            ? data.detail.map((item: any) => item?.msg || "Invalid input").join(" · ")
            : mode === "register" ? "Could not create account" : "Invalid email or password";
        throw new Error(detail);
      }
      if (!data.access_token) throw new Error("The server did not return a sign-in token. Please try again.");

      const verified = await fetch("/api/auth/me", {
        headers: { Authorization: "Bearer " + data.access_token },
        cache: "no-store",
      });
      const account = await readApiResponse<{ id?: number; email?: string; detail?: string }>(verified);
      if (!verified.ok || !account.id) {
        throw new Error(account.detail || "Your account was created, but Astra could not verify the new session. Please sign in.");
      }

      sessionStorage.setItem("astra_guest_token", data.access_token);
      setToken(data.access_token);
      setEmail(account.email || email.trim());
      setPassword("");
      setAuthNotice(mode === "register"
        ? "Your account is ready. Your Astra workspace is now connected to this account."
        : "Welcome back. You are signed in and your workspace is ready.");
      setAuthOpen(false);
      await Promise.all([
        refreshWorkspace(data.access_token),
        refreshConversations(data.access_token, ""),
      ]);
      await restoreActiveConversation(data.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }


  async function uploadDocument(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !token) return;
    const form = new FormData();
    form.append("file", file);
    setUploading(true); setDocumentNotice("");
    try {
      const res = await fetch("/api/documents", {method:"POST",headers:{Authorization:"Bearer "+token},body:form});
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      setDocuments(items=>[{id:data.id,filename:data.filename,file_type:data.file_type,chunk_count:data.chunk_count},...items]);
      setDocumentNotice("تم رفع الملف وتجهيزه للبحث بنجاح.");
    } catch(err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر رفع الملف");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function backfillDocumentEmbeddings() {
    if (!token || embeddingBackfillBusy) return;
    setEmbeddingBackfillBusy(true);
    setDocumentNotice("");
    try {
      const res = await fetch("/api/documents/embeddings/backfill?batch_size=64", {
        method: "POST",
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<{processed:number;remaining:number;embedding_model:string;detail?:string}>(res);
      if (!res.ok) throw new Error(data.detail || "Could not build the semantic index");
      setDocumentNotice(data.remaining > 0
        ? `تم إنشاء Embeddings لـ ${data.processed} مقطع. متبقي ${data.remaining}؛ اضغط مرة أخرى لاستكمال الفهرسة.`
        : `اكتملت الفهرسة الدلالية. تمت معالجة ${data.processed} مقطع باستخدام ${data.embedding_model}.`);
    } catch (err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر إنشاء الفهرس الدلالي.");
    } finally {
      setEmbeddingBackfillBusy(false);
    }
  }

  async function removeDocument(id: number) {
    const document = documents.find(item => item.id === id);
    if (!document || !token || !window.confirm("Delete " + document.filename + " and its indexed chunks? Past run source records will remain as metadata.")) return;
    try {
      const res = await fetch("/api/documents/"+id,{method:"DELETE",headers:{Authorization:"Bearer "+token}});
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Could not delete document");
      setDocuments(items=>items.filter(item=>item.id!==id));
      setDocumentNotice("تم حذف المستند وفهرسته من مساحة العمل. سجل المصادر السابق محفوظ.");
    } catch (err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر حذف المستند.");
    }
  }

  async function searchDocuments(e: FormEvent) {
    e.preventDefault();
    const query = documentSearch.trim();
    if (!token) return;
    if (!query) { setDocumentSearchResults([]); return; }
    if (query.length < 2) { setDocumentNotice("اكتب حرفين على الأقل للبحث داخل محتوى المستندات."); return; }
    setDocumentSearchBusy(true);
    setDocumentNotice("");
    try {
      const res = await fetch("/api/documents/search?q=" + encodeURIComponent(query) + "&limit=50", { headers: { Authorization: "Bearer " + token } });
      const data = await readApiResponse<{ results: DocumentSearchResult[]; detail?: string }>(res);
      if (!res.ok) throw new Error(data.detail || "تعذر البحث داخل المستندات.");
      setDocumentSearchResults(data.results || []);
      setDocumentPreview(null);
      if (!data.results?.length) setDocumentNotice("لم يتم العثور على نتائج داخل المستندات.");
    } catch (err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر البحث داخل المستندات.");
    } finally { setDocumentSearchBusy(false); }
  }

  async function previewDocument(id: number, query = "") {
    if (!token) return;
    setDocumentPreviewBusy(true);
    setDocumentNotice("");
    try {
      const params = new URLSearchParams({ limit: "50" });
      if (query.trim()) params.set("q", query.trim());
      const res = await fetch("/api/documents/" + id + "/chunks?" + params.toString(), { headers: { Authorization: "Bearer " + token } });
      const data = await readApiResponse<DocumentPreview & { detail?: string }>(res);
      if (!res.ok) throw new Error(data.detail || "تعذر فتح معاينة المستند.");
      setDocumentPreview(data);
    } catch (err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر فتح معاينة المستند.");
    } finally { setDocumentPreviewBusy(false); }
  }

  async function renameDocument(id: number) {
    const document = documents.find(item => item.id === id);
    if (!document || !token) return;
    const proposed = window.prompt("New filename (keep the ." + document.file_type + " extension):", document.filename);
    if (proposed === null) return;
    const filename = proposed.trim();
    if (!filename || filename.length > 255) { setDocumentNotice("اسم الملف مطلوب وبحد أقصى 255 حرفًا."); return; }
    try {
      const res = await fetch("/api/documents/" + id + "?filename=" + encodeURIComponent(filename), { method: "PATCH", headers: { Authorization: "Bearer " + token } });
      const data = await readApiResponse<{ id: number; filename: string; detail?: string }>(res);
      if (!res.ok) throw new Error(data.detail || "تعذر إعادة تسمية الملف.");
      setDocuments(items => items.map(item => item.id === id ? { ...item, filename: data.filename } : item));
      setDocumentPreview(current => current?.document_id === id ? { ...current, filename: data.filename } : current);
      setDocumentNotice("تم تحديث اسم المستند.");
    } catch (err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر إعادة تسمية الملف.");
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
      setTasks(items => [data, ...items]);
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
    if (res.ok) setTasks(items => items.map(item => item.id === id ? { ...item, status: "completed" } : item));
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
      setMemories(items => [data, ...items]);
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
    if (res.ok) setMemories(items => items.filter(item => item.id !== id));
  }

  async function loadToolExecutionHistory(runId: number, accessToken: string) {
    try {
      const historyRes = await fetch("/api/agent-runs/" + runId + "/tool-executions", {
        headers: { Authorization: "Bearer " + accessToken },
      });
      const historyData = await readApiResponse<ToolExecutionHistory>(historyRes);
      if (!historyRes.ok) throw new Error("Could not load tool execution history");
      setToolHistory(historyData);
      setToolHistoryNotice("");
    } catch {
      setToolHistory(null);
      setToolHistoryNotice("تعذر تحميل سجل تنفيذ الأدوات لهذه المحادثة.");
    }
    try {
      const documentsRes = await fetch("/api/agent-runs/" + runId + "/document-sources", {
        headers: { Authorization: "Bearer " + accessToken },
      });
      if (!documentsRes.ok) throw new Error("Could not load RAG document history");
      const documentsData = await readApiResponse<{ document_sources: RunDocumentSource[] }>(documentsRes);
      setRunDocumentSources(documentsData.document_sources || []);
    } catch {
      setRunDocumentSources([]);
    }
  }

  async function restoreActiveConversation(accessToken: string) {
    const savedConversationId = Number(sessionStorage.getItem("astra_active_conversation_id"));
    if (!Number.isSafeInteger(savedConversationId) || savedConversationId <= 0) return;
    try {
      const headers = { Authorization: "Bearer " + accessToken };
      const [messagesRes, runsRes] = await Promise.all([
        fetch("/api/conversations/" + savedConversationId + "/messages", { headers }),
        fetch("/api/conversations/" + savedConversationId + "/agent-runs", { headers }),
      ]);
      if (messagesRes.status === 404 || runsRes.status === 404) {
        sessionStorage.removeItem("astra_active_conversation_id");
        return;
      }
      const [messageRows, runs] = await Promise.all([
        readApiResponse<Message[]>(messagesRes),
        readApiResponse<ConversationRun[]>(runsRes),
      ]);
      if (!messagesRes.ok || !runsRes.ok) throw new Error("Could not restore conversation");
      setConversationId(savedConversationId);
      setMessages(messageRows.map(item => ({ role: item.role, content: item.content })));
      setConversationRuns(runs);
      const latestRun = runs[0];
      setSelectedRunId(latestRun?.run_id);
      if (latestRun) {
        await loadToolExecutionHistory(latestRun.run_id, accessToken);
      } else {
        setToolHistory(null);
        setRunDocumentSources([]);
        setToolHistoryNotice("لا يوجد سجل تشغيل مرتبط بهذه المحادثة بعد.");
      }
    } catch {
      setToolHistory(null);
      setToolHistoryNotice("تعذر استعادة المحادثة وسجل التنفيذ.");
    }
  }

  async function saveConversationTitle(id: number) {
    const title = editingConversationTitle.trim();
    if (!title || title.length > 200 || !token || savingConversation) return;
    setSavingConversation(true);
    try {
      const res = await fetch("/api/conversations/" + id + "?title=" + encodeURIComponent(title), {
        method: "PATCH",
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<{ id: number; title: string } | { detail?: string }>(res);
      if (!res.ok) throw new Error("detail" in data && data.detail ? data.detail : "تعذر إعادة تسمية المحادثة.");
      setEditingConversationId(null);
      setEditingConversationTitle("");
      await refreshConversations(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "تعذر إعادة تسمية المحادثة.");
    } finally {
      setSavingConversation(false);
    }
  }

  async function removeConversation(id: number) {
    if (!token || busy || loadingConversationId !== null) return;
    if (!window.confirm("هل أنت متأكد من حذف هذه المحادثة ورسائلها وسجل تشغيلاتها؟ لا يمكن التراجع عن الحذف.")) return;
    setSavingConversation(true);
    try {
      const res = await fetch("/api/conversations/" + id, {
        method: "DELETE",
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse<{ deleted?: boolean; detail?: string }>(res);
      if (!res.ok || !data.deleted) throw new Error(data.detail || "تعذر حذف المحادثة.");
      if (conversationId === id) startNewConversation();
      setConversations(items => items.filter(item => item.id !== id));
      setEditingConversationId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "تعذر حذف المحادثة.");
    } finally {
      setSavingConversation(false);
    }
  }

  async function openConversation(id: number) {
    if (!token || busy || loadingConversationId === id) return;
    setLoadingConversationId(id);
    setError("");
    setToolHistory(null);
    setRunDocumentSources([]);
    setToolHistoryNotice("");
    setMessages([]);
    setConversationRuns([]);
    setSelectedRunId(undefined);
    try {
      const headers = { Authorization: "Bearer " + token };
      const [messagesRes, runsRes] = await Promise.all([
        fetch("/api/conversations/" + id + "/messages", { headers }),
        fetch("/api/conversations/" + id + "/agent-runs", { headers }),
      ]);
      if (messagesRes.status === 404 || runsRes.status === 404) {
        throw new Error("المحادثة غير موجودة أو لا تملك صلاحية الوصول إليها.");
      }
      const [messageRows, runs] = await Promise.all([
        readApiResponse<Message[]>(messagesRes),
        readApiResponse<ConversationRun[]>(runsRes),
      ]);
      if (!messagesRes.ok || !runsRes.ok) throw new Error("تعذر تحميل المحادثة.");
      setConversationId(id);
      sessionStorage.setItem("astra_active_conversation_id", String(id));
      setMessages(messageRows.map(item => ({ role: item.role, content: item.content })));
      setConversationRuns(runs);
      const latestRun = runs[0];
      setSelectedRunId(latestRun?.run_id);
      if (latestRun) {
        await loadToolExecutionHistory(latestRun.run_id, token);
      } else {
        setToolHistory(null);
        setToolHistoryNotice("لا يوجد سجل تشغيل مرتبط بهذه المحادثة بعد.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "تعذر فتح المحادثة.");
    } finally {
      setLoadingConversationId(null);
    }
  }

  function startNewConversation() {
    if (busy || loadingConversationId !== null) return;
    sessionStorage.removeItem("astra_active_conversation_id");
    setConversationId(undefined);
    setMessages([]);
    setConversationRuns([]);
    setSelectedRunId(undefined);
    setToolHistory(null);
    setRunDocumentSources([]);
    setToolHistoryNotice("");
    setError("");
  }

  async function send(e: FormEvent) {
    e.preventDefault(); if(!input.trim() || busy || loadingConversationId !== null) return;
    const message=input.trim(); setInput(""); setMessages(m=>[...m,{role:"user",content:message}]); setBusy(true); setError("");
    try {
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId,browser_session_id:browserSelectedSessionId || null,orchestrate})});
      const data=await readApiResponse(res);
      if (!res.ok) {
        const failedRunId = Number(res.headers.get("X-Agent-Run-ID"));
        const failedConversationId = Number(res.headers.get("X-Agent-Conversation-ID"));
        if (Number.isSafeInteger(failedConversationId) && failedConversationId > 0) {
          setConversationId(failedConversationId);
          sessionStorage.setItem("astra_active_conversation_id", String(failedConversationId));
          await refreshConversations(token);
        }
        if (Number.isSafeInteger(failedConversationId) && failedConversationId > 0 && Number.isSafeInteger(failedRunId) && failedRunId > 0) {
          const runsRes = await fetch("/api/conversations/" + failedConversationId + "/agent-runs", {
            headers: { Authorization: "Bearer " + token },
          });
          if (runsRes.ok) {
            const runs = await readApiResponse<ConversationRun[]>(runsRes);
            setConversationRuns(runs);
            setSelectedRunId(failedRunId);
          }
          await loadToolExecutionHistory(failedRunId, token);
        } else if (Number.isSafeInteger(failedRunId) && failedRunId > 0) {
          await loadToolExecutionHistory(failedRunId, token);
        }
        throw new Error(data.detail || "Request failed");
      }
      if (typeof data.run_id === "number" && typeof data.conversation_id === "number") {
        const runsRes = await fetch("/api/conversations/" + data.conversation_id + "/agent-runs", {
          headers: { Authorization: "Bearer " + token },
        });
        if (runsRes.ok) {
          setConversationRuns(await readApiResponse<ConversationRun[]>(runsRes));
        }
        setSelectedRunId(data.run_id);
        await loadToolExecutionHistory(data.run_id, token);
      } else {
        setToolHistory(null);
        setToolHistoryNotice("سجل التنفيذ غير متاح لهذا التشغيل.");
      }
      setConversationId(data.conversation_id);
      sessionStorage.setItem("astra_active_conversation_id", String(data.conversation_id));
      await refreshConversations(token);
      if (data.browser_plan?.actions?.length) {
        setBrowserPlan(data.browser_plan.actions as BrowserActionDraft[]);
        setBrowserPlanInstruction(message);
        setBrowserApprovals({});
        setBrowserRunResult(null);
        setBrowserNotice("Astra prepared a review-only browser plan from your chat request. "+(data.browser_plan.explanation || "Review the steps and approve each state-changing action before execution."));
      }
      setMessages(m=>[...m,{role:"assistant",content:data.response,run:{agent:data.agent,agents_used:Array.isArray(data.agents_used)?data.agents_used:[],workflow_trace:Array.isArray(data.workflow_trace)?data.workflow_trace:[],workflow_status:data.workflow_status,quality_checks:data.quality_checks}}]);
    } catch(err) { setError(err instanceof Error ? err.message : "Something went wrong"); }
    finally { setBusy(false); }
  }

  const latestAssistantMessage = [...messages].reverse().find(message=>message.role==="assistant");

  const views = [
    {id:"assistant",label:"المساعد",icon:"✦",title:"مساعدك الذكي",description:"اسأل، ابحث، اكتب، وخلي Astra تنسق العمل بين المتخصصين."},
    {id:"agents",label:"الفريق",icon:"🐉",title:"فريق Astra",description:"اختار التخصص اللي يساعدك، أو سيب Astra تختار الفريق المناسب تلقائيًا."},
    {id:"files",label:"الملفات",icon:"▤",title:"مكتبة المعرفة",description:"ارفع ملفاتك وابحث في محتواها أو اطلب من Astra تلخيصها."},
    {id:"tasks",label:"المهام والذاكرة",icon:"✓",title:"مهامك وذاكرتك",description:"رتب اللي عليك واحفظ المعلومات اللي تحب Astra تفتكرها."},
    {id:"browser",label:"المتصفح",icon:"◎",title:"المتصفح الآمن",description:"حدد المواقع المسموح بها وراجع كل خطوة قبل تنفيذها."},
    {id:"integrations",label:"التكاملات",icon:"⤴",title:"التكاملات",description:"اربط الخدمات المتاحة بحسابك وتابع حالة الاتصال."},
  ] as const;
  const currentView = views.find(view=>view.id===activeView) ?? views[0];
  const selectedRun = conversationRuns.find(run=>run.run_id===selectedRunId);
  const agentNames: Record<string,string> = {research:"Nyx · البحث",coding:"Pyra · البرمجة",rag:"Quill · المعرفة",task:"Volt · المهام",memory:"Echo · الذاكرة",email:"Ember · البريد",data_analyst:"Atlas · البيانات",browser:"Zephyr · المتصفح",planner:"Orion · التخطيط",writer:"Scribe · الكتابة",tutor:"Sage · التعليم",translator:"Lingo · الترجمة"};
  const reviewStatusLabel = (status:string) => status==="completed"?"اكتملت":status==="not_required_single_specialist"?"مش مطلوبة لطلب خبير واحد":status;

  return <main className="shell" data-view={activeView}>
    <header className="top">
      <button type="button" className="brand" aria-label="العودة للرئيسية" onClick={()=>setActiveView("assistant")}>✦ ASTRA<span>.AI</span></button>
      <nav className="workspace-nav" aria-label="أقسام مساحة العمل">
        {views.map(view=><button key={view.id} type="button" className={activeView===view.id?"active":""} aria-current={activeView===view.id?"page":undefined} onClick={()=>setActiveView(view.id)}><span aria-hidden="true">{view.icon}</span>{view.label}{view.id==="files"&&documents.length>0?<small>{documents.length}</small>:null}{view.id==="tasks"&&tasks.filter(task=>task.status!=="completed").length>0?<small>{tasks.filter(task=>task.status!=="completed").length}</small>:null}</button>)}
      </nav>
      <div className="account-actions">
        <button type="button" className="account-button" onClick={()=>{if(email){if(window.confirm("تسجيل الخروج من حساب Astra؟")){sessionStorage.removeItem("astra_guest_token");window.location.reload();}}else{setAuthOpen(true);setError("");setAuthNotice("");}}}>{email?"حسابي · "+email:"دخول / إنشاء حساب"}</button>
        <div className="status"><span className="status-dot"/> {token?"مساحة العمل جاهزة":"وضع الضيف"}</div>
      </div>
    </header>
    <section className="hero"><div className="eyebrow">مساحة Astra · كل أدواتك في مكان واحد</div><h1>{currentView.title}</h1><p>{currentView.description}</p></section>
    {authOpen&&<div className="auth-backdrop" role="presentation" onMouseDown={event=>{if(event.target===event.currentTarget)setAuthOpen(false);}}><section className="auth-dialog" role="dialog" aria-modal="true" aria-labelledby="auth-title" dir="rtl"><button type="button" className="auth-close" aria-label="إغلاق" onClick={()=>setAuthOpen(false)}>×</button><div className="eyebrow">حساب Astra</div><h2 id="auth-title">{authMode==="register"?"أنشئ حسابك":"أهلًا بعودتك"}</h2><p>احفظ محادثاتك وملفاتك وتكاملاتك في مساحة خاصة بك.</p><form onSubmit={authenticate}><label>البريد الإلكتروني<input type="email" value={email} onChange={e=>setEmail(e.target.value)} autoComplete="email" required/></label><label>كلمة المرور<input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={authMode==="register"?10:1} maxLength={128} autoComplete={authMode==="register"?"new-password":"current-password"} required/></label><button type="submit" className="auth-submit" disabled={busy}>{busy?"جاري الاتصال…":authMode==="register"?"إنشاء حساب":"تسجيل الدخول"}</button></form><div className="auth-links"><button type="button" onClick={()=>{setAuthMode(authMode==="register"?"login":"register");setError("");setAuthNotice("");}}>{authMode==="register"?"عندي حساب بالفعل":"إنشاء حساب جديد"}</button><button type="button" onClick={()=>void requestPasswordReset()} disabled={busy}>نسيت كلمة المرور؟</button></div>{authNotice&&<p className="auth-success" role="status">{authNotice}</p>}{resetNotice&&<p className="auth-success" role="status">{resetNotice}</p>}{error&&<p className="auth-error" role="alert">{error}</p>}<small>وضع الضيف يظل متاحًا بدون حساب. استخدم الحساب لحفظ بياناتك بأمان بين الجلسات.</small></section></div>}
    <section className="layout">
      <aside className="sidebar">
        <div className="side-label">🐉 ASTRA DRAGON COUNCIL</div>
        <div className="agent-note">Twelve specialist dragons work behind the scenes. Astra selects the right expert automatically and coordinates handoffs and independent review for requests that need several specialists.</div>
         <div className="dragon-roster" aria-label="متخصصو Astra">
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("ابحث على الويب وتحقق من المصادر لمساعدتي في: ");}}><span>🐲</span><div><strong>Nyx · البحث</strong><small>الأدلة والمصادر والتحقق</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("راجع الكود وساعدني في إصلاحه أو تصميمه: ");}}><span>🔥</span><div><strong>Pyra · البرمجة</strong><small>حل المشاكل وتصميم الأنظمة</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("ابحث داخل المستندات والملفات وأجب عن: ");}}><span>📚</span><div><strong>Quill · المعرفة</strong><small>الملفات والاسترجاع والمراجع</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("اعمل خطة تنفيذية وحوّل المطلوب إلى مهام: ");}}><span>⚡</span><div><strong>Volt · المهام</strong><small>الخطط والأولويات والمتابعة</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("افتكر المعلومات المحفوظة وساعدني في: ");}}><span>🧠</span><div><strong>Echo · الذاكرة</strong><small>سياقك الشخصي واسترجاعه</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("اكتب بريدًا إلكترونيًا أو ساعدني في صياغة رسالة: ");}}><span>✉️</span><div><strong>Ember · البريد</strong><small>الرسائل والصياغة الواضحة</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>{setActiveView("assistant");setInput("حلل البيانات واستخرج الأنماط والرؤى من: ");}}><span>📊</span><div><strong>Atlas · البيانات</strong><small>التحليل والأنماط والرؤى</small></div><b>ابدأ معه ←</b></button>
           <button type="button" className="dragon-card" onClick={()=>setActiveView("browser")}><span>🪽</span><div><strong>Zephyr · المتصفح</strong><small>تصفح الويب بموافقتك</small></div><b>افتح المتصفح ←</b></button>
        </div>
        <div className="conversation-panel">
          <div className="conversation-panel-heading"><span>YOUR CHATS</span><button type="button" onClick={startNewConversation} disabled={busy || loadingConversationId !== null}>＋ New</button></div>
          <form className="conversation-search" onSubmit={e=>{e.preventDefault();if(token)void refreshConversations(token,conversationSearch);}}>
            <input value={conversationSearch} onChange={e=>setConversationSearch(e.target.value)} placeholder="Search chats and messages…" aria-label="Search conversations" />
            <button type="submit" disabled={!token || savingConversation}>Search</button>
            {conversationSearch && <button type="button" aria-label="Clear search" onClick={()=>{setConversationSearch("");if(token)void refreshConversations(token,"");}}>×</button>}
          </form>
          <div className="conversation-list">
            {conversations.length === 0 ? <p className="conversation-empty">{conversationSearch.trim()?"No matching conversations.":"No conversations yet."}</p> : conversations.map(item=><div className={"conversation-row "+(conversationId===item.id?"active":"")} key={item.id}>
              {editingConversationId===item.id ? <form className="conversation-rename" onSubmit={e=>{e.preventDefault();void saveConversationTitle(item.id);}}>
                <input autoFocus value={editingConversationTitle} maxLength={200} onChange={e=>setEditingConversationTitle(e.target.value)} aria-label="Conversation title" />
                <button type="submit" disabled={savingConversation || !editingConversationTitle.trim()}>Save</button>
                <button type="button" disabled={savingConversation} onClick={()=>setEditingConversationId(null)}>×</button>
              </form> : <>
                <button type="button" title={item.title} disabled={busy || loadingConversationId!==null || savingConversation} aria-current={conversationId===item.id?"page":undefined} className="conversation-item" onClick={()=>openConversation(item.id)}>
                  <span>{item.title || "New conversation"}</span>
                  {loadingConversationId===item.id && <small>Loading…</small>}
                </button>
                <div className="conversation-actions">
                  <button type="button" title="Rename conversation" aria-label={"Rename "+item.title} disabled={busy || loadingConversationId!==null || savingConversation} onClick={()=>{setEditingConversationId(item.id);setEditingConversationTitle(item.title);}}>✎</button>
                  <button type="button" title="Delete conversation" aria-label={"Delete "+item.title} disabled={busy || loadingConversationId!==null || savingConversation} onClick={()=>void removeConversation(item.id)}>×</button>
                </div>
              </>}
            </div>)}
          </div>
          {conversationNotice && <p className="conversation-empty" role="status">{conversationNotice}</p>}
        </div>
      </aside>
      <section className="chat"><div className="chat-head"><strong>✦ Astra · المساعد</strong><div className="chat-head-tools"><div className="orchestrator-toggle" aria-label="التنسيق التلقائي للفريق"><span><b>Orchestrator تلقائي</b><small>اختيار الخبراء ومراجعة الإجابة</small></span></div><small>{token?"مساحة العمل جاهزة":"جاري الاتصال…"}</small></div></div>
        <div className="guest-mode-banner">🐉 Guest preview · No account or sign-in required</div>
        {false ? <div className="welcome"><div className="orb"/><h2>Your workspace is waiting</h2><p>Guest preview is connecting.</p></div> : <>
        <section className="browser-panel" style={{margin:"12px 16px",padding:14,borderRadius:12,border:"1px solid rgba(255,255,255,.1)",background:"rgba(255,255,255,.035)"}}>
          <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:10,flexWrap:"wrap"}}>
            <div><strong>Browser access · Cloud setup</strong><div style={{fontSize:12,color:"#aaa6c2",marginTop:4}}>Allow only the website hostnames Astra may reach in an isolated cloud browser.</div></div>
            <span style={{fontSize:11,padding:"4px 8px",borderRadius:20,border:"1px solid #8a6b3d",color:"#e6c58e"}}>{browserSessions.some(s=>s.can_execute && s.status!=="closed") ? "Cloud provider ready" : "Provider not configured"}</span>
          </div>
          <form onSubmit={saveBrowserSession} style={{display:"flex",gap:8,marginTop:12}}>
            <input value={browserDomains} onChange={e=>setBrowserDomains(e.target.value)} aria-label="Approved website hostnames" placeholder="example.com, docs.example.com" style={{flex:1,minWidth:0,padding:9,borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"white"}} />
            <button type="submit" disabled={browserBusy || !browserDomains.trim()} style={{padding:"9px 14px",borderRadius:8,border:0,background:"#19b7a4",color:"white"}}>{browserBusy?"Saving...":"Save list"}</button>
          </form>
          <p style={{fontSize:11,color:"#aaa6c2",margin:"8px 0 0"}}>Browserbase is disabled until its server-side credentials and feature flag are configured. Runs are temporary; cookies and login state are not saved between runs. Astra never reads local Chrome cookies or profiles.</p>
          {browserSessions.map(session=><div key={session.session_id} style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,padding:"8px 0",borderTop:"1px solid rgba(255,255,255,.07)",marginTop:8}}>
            <div style={{minWidth:0}}><div style={{fontSize:12,color:"#eee",overflowWrap:"anywhere"}}>{session.allowed_domains.join(", ")}</div><div style={{fontSize:11,color:"#aaa6c2"}}>#{session.session_id} · {session.status} · {session.can_execute?"ready":"setup only"}</div></div>
            {session.status!=="closed" && <button type="button" onClick={()=>void closeBrowserSession(session.session_id)} disabled={browserBusy} style={{padding:"6px 9px",borderRadius:7,border:"1px solid #514b68",background:"transparent",color:"#ddd"}}>Close</button>}
          </div>)}

          <div style={{borderTop:"1px solid rgba(255,255,255,.08)",marginTop:12,paddingTop:12}}>
            <strong style={{fontSize:13}}>Manual browser run builder</strong>
            <p style={{fontSize:11,color:"#aaa6c2",margin:"5px 0 10px"}}>Build one temporary sequence, or ask for an interactive browser task in the main chat while this configuration is selected. Astra will prepare a plan only; every click, form fill, selection, or key press needs your approval.</p>
            <select aria-label="Browser configuration" value={browserSelectedSessionId} onChange={e=>{setBrowserSelectedSessionId(e.target.value?Number(e.target.value):"");setBrowserApprovals({});setBrowserRunResult(null);}} style={{width:"100%",padding:9,borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"white",marginBottom:10}}>
              <option value="">Choose an approved website list</option>
              {browserSessions.filter(s=>s.status!=="closed").map(s=><option key={s.session_id} value={s.session_id}>#{s.session_id} · {s.allowed_domains.join(", ")} {s.can_execute?"(ready)":"(not configured)"}</option>)}
            </select>
            <div style={{display:"grid",gridTemplateColumns:"minmax(0,1fr)",gap:6,marginBottom:10}}>
              <label htmlFor="browser-cookie-policy" style={{fontSize:12,color:"#ddd"}}>Cookie consent policy</label>
              <select id="browser-cookie-policy" value={browserCookiePolicy} onChange={e=>setBrowserCookiePolicy(e.target.value as BrowserCookiePolicy)} style={{width:"100%",padding:9,borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"white"}}>
                <option value="reject_optional">Reject optional cookies (recommended)</option>
                <option value="ask">Ask me — never click automatically</option>
                <option value="accept_all">Accept all cookies (my explicit choice)</option>
              </select>
              <p style={{fontSize:11,color:"#aaa6c2",margin:"0 0 3px"}}>Guest mode is normal: cookie consent does not require a website account. Astra will reject optional cookies when a clear button exists; it will never silently choose Accept all.</p>
            </div>
            <div style={{padding:10,borderRadius:8,border:"1px solid rgba(129,117,232,.3)",background:"rgba(129,117,232,.07)",marginBottom:10}}>
              <label htmlFor="browser-task-instruction" style={{fontSize:12,color:"#e5e0ff"}}>Tell Astra what to do</label>
              <textarea id="browser-task-instruction" value={browserPlanInstruction} onChange={e=>setBrowserPlanInstruction(e.target.value)} placeholder="Example: Open example.com and summarize the main sections." rows={2} maxLength={3000} style={{width:"100%",boxSizing:"border-box",marginTop:6,padding:9,borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"white",resize:"vertical"}} />
              <button type="button" onClick={()=>void planBrowserTask()} disabled={browserBusy || !browserSelectedSessionId || !browserPlanInstruction.trim() || !browserSessions.find(s=>s.session_id===browserSelectedSessionId)?.can_execute} style={{marginTop:7,padding:"8px 11px",borderRadius:8,border:0,background:"#19b7a4",color:"white"}}>{browserBusy?"Planning...":"Ask Astra to build the plan"}</button>
              <p style={{fontSize:10,color:"#aaa6c2",margin:"6px 0 0"}}>Astra proposes steps only. It does not execute them; every click, form entry, selection, or key press still needs your approval.</p>
            </div>
            <div style={{display:"grid",gap:8}}>
              {browserPlan.map((action,index)=><div key={index} style={{padding:10,borderRadius:8,border:"1px solid #29404b",background:"#0d1820"}}>
                <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:8}}>
                  <span style={{fontSize:11,color:"#aaa6c2"}}>Step {index+1}</span>
                  <select aria-label={"Action for step "+(index+1)} value={action.kind} onChange={e=>updateBrowserPlan(index,{kind:e.target.value as BrowserActionKind})} style={{flex:1,padding:7,borderRadius:7,border:"1px solid #29404b",background:"#242238",color:"white"}}>
                    {(["navigate","snapshot","scroll","click","fill","select_option","press"] as BrowserActionKind[]).map(kind=><option key={kind} value={kind}>{kind}</option>)}
                  </select>
                  <button type="button" onClick={()=>{setBrowserPlan(items=>items.filter((_,i)=>i!==index));setBrowserApprovals({});setBrowserRunResult(null);}} disabled={browserPlan.length===1} style={{padding:"6px 8px",borderRadius:7,border:"1px solid #514b68",background:"transparent",color:"#ddd"}}>Remove</button>
                </div>
                {action.kind==="navigate" && <input aria-label={"URL for step "+(index+1)} value={action.url||""} onChange={e=>updateBrowserPlan(index,{...action,url:e.target.value})} placeholder="https://example.com" style={{width:"100%",padding:8,borderRadius:7,border:"1px solid #29404b",background:"#242238",color:"white"}} />}
                {["click","fill","select_option","press"].includes(action.kind) && <input aria-label={"CSS selector for step "+(index+1)} value={action.selector||""} onChange={e=>updateBrowserPlan(index,{...action,selector:e.target.value})} placeholder="CSS selector, e.g. input[name=email]" style={{width:"100%",padding:8,borderRadius:7,border:"1px solid #29404b",background:"#242238",color:"white",marginBottom:action.kind==="click"?0:7}} />}
                {["fill","select_option","press"].includes(action.kind) && <input aria-label={"Value for step "+(index+1)} type={action.kind==="fill" && action.selector?.toLowerCase().includes("password")?"password":"text"} value={action.value||""} onChange={e=>updateBrowserPlan(index,{...action,value:e.target.value})} placeholder={action.kind==="press"?"Key, e.g. Enter":"Value"} style={{width:"100%",padding:8,borderRadius:7,border:"1px solid #29404b",background:"#242238",color:"white"}} />}
                {browserApprovals[index] && <div style={{marginTop:8,padding:8,borderRadius:7,background:"rgba(129,117,232,.1)",border:"1px solid rgba(129,117,232,.3)"}}>
                  <div style={{fontSize:11,color:"#d8d2ff"}}>Approval: {browserApprovals[index].status} · {action.kind} {action.selector||action.url||""}</div>
                  {action.value!==undefined && <div style={{fontSize:11,color:"#aaa6c2",overflowWrap:"anywhere",marginTop:3}}>Exact value: {action.value}</div>}
                  {browserApprovals[index].status==="pending" && <div style={{display:"flex",gap:7,marginTop:7}}>
                    <button type="button" onClick={()=>void decideBrowserApproval(index,"approve")} disabled={browserBusy} style={{padding:"6px 9px",borderRadius:7,border:0,background:"#4d8c70",color:"white"}}>Approve</button>
                    <button type="button" onClick={()=>void decideBrowserApproval(index,"reject")} disabled={browserBusy} style={{padding:"6px 9px",borderRadius:7,border:"1px solid #80545c",background:"transparent",color:"#f0b7bd"}}>Reject</button>
                  </div>}
                </div>}
              </div>)}
            </div>
            <div style={{display:"flex",gap:8,flexWrap:"wrap",marginTop:10}}>
              <button type="button" onClick={addBrowserPlanStep} disabled={browserBusy || browserPlan.length>=20} style={{padding:"8px 11px",borderRadius:8,border:"1px solid #514b68",background:"transparent",color:"#ddd"}}>＋ Add step</button>
              <button type="button" onClick={()=>void prepareBrowserApprovals()} disabled={browserBusy || !browserSelectedSessionId || !browserSessions.find(s=>s.session_id===browserSelectedSessionId)?.can_execute} style={{padding:"8px 11px",borderRadius:8,border:0,background:"#19b7a4",color:"white"}}>{browserBusy?"Working...":"Review & prepare approvals"}</button>
              <button type="button" onClick={()=>void executeBrowserPlan()} disabled={browserBusy || !browserSelectedSessionId || !browserSessions.find(s=>s.session_id===browserSelectedSessionId)?.can_execute || browserPlan.some((a,i)=>browserActionNeedsApproval(a.kind)&&browserApprovals[i]?.status!=="approved")} style={{padding:"8px 11px",borderRadius:8,border:0,background:"#4d8c70",color:"white"}}>{browserBusy?"Running...":"Run approved plan"}</button>
            </div>
            {browserRunResult && <div style={{marginTop:10,padding:10,borderRadius:8,border:"1px solid #365b4a",background:"rgba(77,140,112,.1)"}}>
              <strong style={{fontSize:12}}>Run {browserRunResult.status} · {browserRunResult.provider}</strong>
              {browserRunResult.actions.map((item,index)=><div key={index} style={{borderTop:"1px solid rgba(255,255,255,.08)",marginTop:7,paddingTop:7}}>
                <div style={{fontSize:11,color:"#ddd"}}>Step {index+1}: {item.kind} · {item.status} · {item.verified?"verified":"not independently verified"}</div>
                {item.title && <div style={{fontSize:11,color:"#aaa6c2"}}>{item.title} · {item.origin}</div>}
                {item.snapshot && <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",fontSize:11,color:"#ddd",maxHeight:180,overflow:"auto",margin:"6px 0 0"}}>{item.snapshot}</pre>}
                <div style={{fontSize:10,color:"#aaa6c2",marginTop:4}}>{item.note}</div>
              </div>)}
            </div>}
          </div>
          {browserNotice && <p role="status" style={{fontSize:12,color:"#c8c1ef",marginBottom:0}}>{browserNotice}</p>}
        </section>
        <section className="documents-panel">
          <div className="documents-heading"><strong>My Documents</strong><span>{documents.length} files</span></div>
          <label className="upload-control">
            <span>{uploading ? "Uploading..." : "＋ Upload PDF / DOCX / TXT / CSV / XLSX"}</span>
            <input type="file" accept=".pdf,.docx,.txt,.csv,.xlsx,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={uploadDocument} disabled={uploading} />
          </label>
          <button type="button" className="summary-control" onClick={()=>setInput("لخص المستندات المرفوعة، واذكر أهم الأفكار والمصادر.")}>Summarize my documents</button>
          {documents.length>0 && <button type="button" className="summary-control" onClick={backfillDocumentEmbeddings} disabled={embeddingBackfillBusy}>{embeddingBackfillBusy ? "Building semantic index..." : "Build / update semantic index (64 chunks)"}</button>}
          <form onSubmit={searchDocuments} style={{display:"flex",gap:7,marginTop:10}}>
            <input value={documentSearch} onChange={e=>setDocumentSearch(e.target.value)} placeholder="Search inside your documents..." aria-label="Search document content" style={{minWidth:0,flex:1,padding:9,borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"white"}} />
            <button type="submit" disabled={documentSearchBusy || documentSearch.trim().length<2} style={{padding:"8px 12px",borderRadius:8,border:0,background:"#19b7a4",color:"white"}}>{documentSearchBusy ? "Searching..." : "Search"}</button>
          </form>
          {documentNotice && <p className="document-notice" dir="auto">{documentNotice}</p>}
          {documents.length>0 && <ul className="document-list">{documents.map(doc=><li key={doc.id}>
            <span title={doc.filename}>{doc.filename}</span><small>{doc.chunk_count} chunks</small>
            <button type="button" onClick={()=>previewDocument(doc.id)} aria-label={"Preview "+doc.filename}>View</button>
            <button type="button" onClick={()=>renameDocument(doc.id)} aria-label={"Rename "+doc.filename}>Rename</button>
            <button type="button" onClick={()=>removeDocument(doc.id)} aria-label={"Delete "+doc.filename}>×</button>
          </li>)}</ul>}
          {documentSearchResults.length>0 && <div className="document-search-results" aria-live="polite">
            <strong>Search results ({documentSearchResults.length})</strong>
            {documentSearchResults.map(result=><article key={result.chunk_id} style={{padding:"9px 0",borderBottom:"1px solid rgba(255,255,255,.08)"}}>
              <div style={{display:"flex",justifyContent:"space-between",gap:8,alignItems:"center"}}><strong>{result.filename}</strong><button type="button" onClick={()=>previewDocument(result.document_id,documentSearch)} style={{border:0,borderRadius:6,padding:"5px 8px",background:"#29263d",color:"white"}}>Open</button></div>
              <small>{result.file_type.toUpperCase()}{result.page_number ? " · Page "+result.page_number : ""}{result.structure?.section ? " · "+result.structure.section : ""}{result.structure?.kind === "table_row" ? " · Table row "+(result.structure.row_number ?? "") : ""}</small>
              <p dir="auto" style={{fontSize:13,lineHeight:1.5,margin:"5px 0"}}>{result.snippet}</p>
            </article>)}
          </div>}
          {documentPreview && <div className="document-preview" aria-live="polite" style={{marginTop:12,padding:12,borderRadius:10,border:"1px solid rgba(129,117,232,.35)",background:"rgba(129,117,232,.06)"}}>
            <div style={{display:"flex",justifyContent:"space-between",gap:8,alignItems:"center"}}><strong>{documentPreview.filename}</strong><button type="button" onClick={()=>setDocumentPreview(null)}>Close</button></div>
            <small>{documentPreview.chunks.length} indexed sections shown · Preview only</small>
            {documentPreview.chunks.map(chunk=><article key={chunk.id} style={{padding:"10px 0",borderBottom:"1px solid rgba(255,255,255,.08)"}}>
              <small>Chunk {chunk.id}{chunk.page_number ? " · Page "+chunk.page_number : ""}{chunk.structure?.section ? " · "+chunk.structure.section : ""}{chunk.structure?.kind === "table_row" ? " · Table row "+(chunk.structure.row_number ?? "") : ""}</small>
              <p dir="auto" style={{fontSize:13,lineHeight:1.6,whiteSpace:"pre-wrap",margin:"5px 0"}}>{chunk.content}</p>
            </article>)}
          </div>}
          {documentPreviewBusy && <p className="document-notice">Loading document preview...</p>}
          <p className="document-hint">Files are private to your account. Maximum 10 MB per file. Scanned PDFs are not OCR-supported yet.</p>
        </section>
        <section className="utilities-panel" style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:12,padding:"12px 16px",borderBottom:"1px solid rgba(255,255,255,.08)"}}>
          <div style={{background:"rgba(255,255,255,.035)",border:"1px solid rgba(255,255,255,.08)",borderRadius:12,padding:12}}>
            <div style={{display:"flex",justifyContent:"space-between",marginBottom:8}}><strong>Tasks</strong><small>{tasks.filter(t=>t.status!=="completed").length} pending</small></div>
            <form onSubmit={addTask} style={{display:"flex",gap:6}}>
              <input value={taskDraft} onChange={e=>setTaskDraft(e.target.value)} placeholder="Add a task..." aria-label="New task" style={{minWidth:0,flex:1,padding:8,borderRadius:7,border:"1px solid #29404b",background:"#0d1820",color:"white"}} />
              <button disabled={!taskDraft.trim()} style={{padding:"8px 10px",borderRadius:7,border:0,background:"#19b7a4",color:"white"}}>Add</button>
            </form>
            <ul style={{listStyle:"none",padding:0,margin:"8px 0 0",display:"grid",gap:6}}>
              {tasks.slice(0,5).map(task=><li key={task.id} style={{display:"flex",alignItems:"center",gap:7,fontSize:13}}><button type="button" onClick={()=>completeTask(task.id)} disabled={task.status==="completed"} aria-label={"Complete task "+task.id} style={{border:0,background:"transparent",color:task.status==="completed"?"#70c99b":"#b7b1d5",cursor:"pointer"}}>{task.status==="completed"?"✓":"○"}</button><span dir="auto" style={{textDecoration:task.status==="completed"?"line-through":"none",opacity:task.status==="completed" ? 0.55 : 1}}>{task.description}</span></li>)}
            </ul>
          </div>
          <div style={{background:"rgba(255,255,255,.035)",border:"1px solid rgba(255,255,255,.08)",borderRadius:12,padding:12}}>
            <div style={{display:"flex",justifyContent:"space-between",marginBottom:8}}><strong>Memory</strong><small>{memories.length} saved</small></div>
            <form onSubmit={addMemory} style={{display:"flex",gap:6}}>
              <input value={memoryDraft} onChange={e=>setMemoryDraft(e.target.value)} placeholder="Save something..." aria-label="New memory" style={{minWidth:0,flex:1,padding:8,borderRadius:7,border:"1px solid #29404b",background:"#0d1820",color:"white"}} />
              <button disabled={!memoryDraft.trim()} style={{padding:"8px 10px",borderRadius:7,border:0,background:"#19b7a4",color:"white"}}>Save</button>
            </form>
            <ul style={{listStyle:"none",padding:0,margin:"8px 0 0",display:"grid",gap:6}}>
              {memories.slice(0,4).map(memory=><li key={memory.id} style={{display:"flex",alignItems:"start",gap:7,fontSize:13}}><span dir="auto" style={{flex:1}}>{memory.content}</span><button type="button" onClick={()=>removeMemory(memory.id)} aria-label={"Delete memory "+memory.id} style={{border:0,background:"transparent",color:"#b7b1d5",cursor:"pointer"}}>×</button></li>)}
            </ul>
          </div>
        </section>
        <section className="integrations-panel">
          <article className="integration-card">
            <div className="integration-heading"><div><span className="integration-icon">✉</span><div><h2>Gmail</h2><p>ابحث في رسائلك واعرض محتواها بأمان.</p></div></div><span className={gmailStatus.connected?"integration-state connected":"integration-state"}>{gmailStatus.connected?"متصل":"غير متصل"}</span></div>
            {gmailStatus.connected ? <>
              <p className="integration-account">الحساب: <strong>{gmailStatus.email||"حساب Gmail"}</strong>{gmailStatus.read_only?" · قراءة فقط":""}{gmailStatus.needs_reconnect?" · يحتاج إعادة اتصال":""}</p>
              <form className="gmail-search" onSubmit={searchGmail}><input dir="auto" value={gmailQuery} onChange={e=>setGmailQuery(e.target.value)} aria-label="ابحث في Gmail" placeholder="مثال: in:inbox newer_than:7d"/><button type="submit" disabled={gmailBusy}>{gmailBusy?"جاري البحث…":"ابحث في البريد"}</button><button type="button" className="secondary-button" onClick={()=>void disconnectGmail()} disabled={gmailBusy}>فصل الحساب</button></form>
              {gmailNotice&&<p className="integration-notice" role="status">{gmailNotice}</p>}
              {gmailMessages.length>0&&<div className="gmail-results">{gmailMessages.map(message=><button type="button" className="gmail-message" key={message.id} onClick={()=>void openGmailMessage(message.id)}><strong>{message.subject||"بدون عنوان"}</strong><span>{message.from}</span><small>{message.date} · {message.snippet}</small></button>)}</div>}
              {gmailSelectedMessage&&<article className="gmail-detail"><div><strong>{gmailSelectedMessage.subject||"بدون عنوان"}</strong><button type="button" className="secondary-button" onClick={()=>setGmailSelectedMessage(null)}>إغلاق</button></div><small>من {gmailSelectedMessage.from} · {gmailSelectedMessage.date}</small><p dir="auto">{gmailSelectedMessage.body}</p></article>}
            </> : <div className="integration-connect"><p>{token?"الاتصال يفتح صفحة Google الرسمية لمراجعة الصلاحيات.":"وضع الضيف لا يحفظ ربط البريد. استخدم حسابًا لتفعيل التكاملات."}</p><button type="button" onClick={()=>void connectGmail()} disabled={!token||gmailBusy}>{gmailBusy?"جاري التحضير…":"اربط Gmail"}</button>{gmailNotice&&<p className="integration-notice" role="status">{gmailNotice}</p>}</div>}
          </article>
          <article className="integration-card integration-info"><span className="integration-icon">🔒</span><h2>خصوصيتك تحت سيطرتك</h2><p>Astra لا ترسل بريدًا نيابةً عنك من هذه الشاشة. راجع الصلاحيات قبل ربط الحساب، ويمكنك فصل Gmail في أي وقت.</p><button type="button" className="secondary-button" onClick={()=>setActiveView("assistant")}>العودة للمساعد</button></article>
        </section>
        <div className="messages">{messages.length===0?<div className="welcome"><div className="orb"/><h2>إيه اللي هنشتغل عليه؟</h2><p>اكتب طلبك بطريقتك. Astra هتختار الخبراء المناسبين تلقائيًا، وتنسق بينهم وتراجع العمل المشترك عند الحاجة.</p></div>:messages.map((m,i)=><div key={i} dir="auto" className={"msg "+m.role}><div>{m.content}</div>{m.role==="assistant"&&m.run&&<section className="run-proof" aria-label="تفاصيل تنفيذ التخصصات"><div className="run-proof-heading"><strong>{m.run.agent==="coordinator"?"تنسيق Orchestrator":"تنفيذ التخصص"}</strong><span className={"run-status status-"+(m.run.workflow_status||"completed")}>{m.run.workflow_status==="partial"?"جزئي":m.run.workflow_status==="failed"?"فشل":"اكتمل"}</span></div><div className="agent-chips">{(m.run.agents_used||[]).map(agent=><span key={agent}>{agentNames[agent]||agent}</span>)}</div>{m.run.workflow_trace?.length? <ol className="agent-trace">{m.run.workflow_trace.map((step,index)=><li key={step.agent+index}><b>{agentNames[step.agent]||step.agent}</b><span>{step.status==="completed"?"اشتغل بنجاح":step.status==="plan_prepared"?"جهز خطة للموافقة":step.status==="timed_out"?"انتهت المهلة":step.status==="failed"?"فشل":step.status}</span>{step.attempts&&<small>محاولة {step.attempts}</small>}</li>)}</ol>:null}{m.run.quality_checks?.peer_review?.status&&<small className="peer-review-status">مراجعة الجودة: {reviewStatusLabel(m.run.quality_checks.peer_review.status)}</small>}</section>}</div>)}</div>
        {(toolHistory || toolHistoryNotice) && <section className="tool-history" aria-live="polite">
          <div className="tool-history-heading"><strong>سجل تنفيذ الأدوات</strong>
            {conversationRuns.length > 0 && <select aria-label="اختيار تشغيل سابق" value={selectedRunId ?? ""} onChange={async e=>{const runId=Number(e.target.value);if(!Number.isSafeInteger(runId)||runId<=0)return;setSelectedRunId(runId);await loadToolExecutionHistory(runId,token);}} style={{maxWidth:"58%",padding:"6px 8px",borderRadius:8,border:"1px solid #29404b",background:"#0d1820",color:"#ddd",fontSize:11}}>
              {conversationRuns.map(run=><option key={run.run_id} value={run.run_id}>Run #{run.run_id} · {run.agent} · {run.status}</option>)}
            </select>}
            {toolHistory && <span>Run #{toolHistory.run_id} · {toolHistory.status}</span>}
          </div>
          {selectedRun&&<div className="run-proof saved-run-proof"><div className="run-proof-heading"><strong>فريق التشغيل #{selectedRun.run_id}</strong><span className={"run-status status-"+(selectedRun.workflow_status||selectedRun.status)}>{selectedRun.workflow_status==="partial"?"جزئي":selectedRun.workflow_status==="failed"?"فشل":"اكتمل"}</span></div><div className="agent-chips">{(selectedRun.agents_used||[]).map(agent=><span key={agent}>{agentNames[agent]||agent}</span>)}</div>{selectedRun.workflow_trace?.length?<ol className="agent-trace">{selectedRun.workflow_trace.map((step,index)=><li key={step.agent+index}><b>{agentNames[step.agent]||step.agent}</b><span>{step.status}</span></li>)}</ol>:null}{selectedRun.quality_checks?.peer_review?.status&&<small className="peer-review-status">مراجعة الجودة: {reviewStatusLabel(selectedRun.quality_checks.peer_review.status)}</small>}</div>}
          {runDocumentSources.length > 0 && <div className="run-document-sources"><strong>المستندات المستخدمة في هذا التشغيل</strong><ul>{runDocumentSources.map((source,index)=><li key={source.document_id ?? source.filename + index}><span>{source.filename}</span><small>{source.file_type.toUpperCase()} · {source.chunk_count} مقطع{source.context_chunk_count ? " · + سياق مجاور من " + source.context_chunk_count + " مقطع" : ""}{source.page_numbers.length ? " · صفحات: " + source.page_numbers.join(", ") : ""}</small>{source.retrieval_details?.length ? <details className="retrieval-explanations"><summary>ليه Astra اختارت المقاطع دي؟</summary><ol>{source.retrieval_details.map(detail=><li key={detail.chunk_id ?? String(detail.page_number)}><small>Chunk {detail.chunk_id ?? "—"}{detail.page_number ? " · صفحة " + detail.page_number : ""}{detail.structure?.section ? " · " + detail.structure.section : ""}{detail.structure?.kind === "table_row" ? " · صف " + (detail.structure.row_number ?? "") : ""}{detail.parent_chunk_ids?.length ? " · + " + detail.parent_chunk_ids.length + " مقاطع سياق" : ""} · relevance {Math.round((detail.rerank_score || 0) * 100)}%</small><p dir="auto">{detail.retrieval_reason}</p></li>)}</ol></details> : null}</li>)}</ul></div>}
          {toolHistoryNotice ? <p className="tool-history-empty" dir="auto">{toolHistoryNotice}</p> : toolHistory?.tool_executions.length === 0 ? <p className="tool-history-empty">لم يتم تسجيل أي استدعاء أدوات في هذا التشغيل.</p> : <ol className="tool-history-list">{toolHistory?.tool_executions.map(item => <li key={item.id}>
            <div className="tool-history-main"><strong>{item.tool}</strong><span>{item.operation}</span><span className="tool-history-status">{item.status}</span></div>
            <div className="tool-history-meta"><span>الحالة: {item.status}</span><span>{item.verified ? "تم التحقق" : "غير متحقق"}</span><span>المحاولات: {item.attempts}</span><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></div>
            {Object.keys(item.details || {}).length > 0 && <div className="tool-history-details">{Object.entries(item.details).map(([key,value]) => <span key={key}>{key}: {String(value ?? "—")}</span>)}</div>}
          </li>)}</ol>}
        </section>}
        <form className="composer" onSubmit={send}><input dir="auto" value={input} onChange={e=>setInput(e.target.value)} placeholder="Message Astra..." aria-label="Message Astra"/><button disabled={busy || loadingConversationId !== null || !input.trim()}>{loadingConversationId!==null?"Loading…":busy?"...":"Send ↑"}</button></form><div className="hint">Astra can make mistakes. Review important information.</div>
        </>}
        {error&&<div className="error" dir="auto">{error}</div>}
      </section>
    </section>
  </main>;
}

