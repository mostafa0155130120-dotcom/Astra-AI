"use client";
import { FormEvent, useEffect, useRef, useState } from "react";

type Message = { role: "user" | "assistant"; content: string; attachments?: string[] };
type ConversationItem = { id: number; title: string; created_at?: string };
type UserDocument = { id: number; filename: string; file_type: string; chunk_count: number };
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

async function fetchWithTimeout(input: RequestInfo | URL, init: RequestInit = {}, timeoutMs = 10000): Promise<Response> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } finally {
    window.clearTimeout(timeout);
  }
}

export default function Home() {
  const [token,setToken] = useState("");
  const [isGuest,setIsGuest] = useState(false);
  const [authReady,setAuthReady] = useState(false);
  const [authMode,setAuthMode] = useState<"login"|"register">("login");
  const [authEmail,setAuthEmail] = useState("");
  const [authPassword,setAuthPassword] = useState("");
  const [authBusy,setAuthBusy] = useState(false);
  const [authError,setAuthError] = useState("");
  const [messages,setMessages] = useState<Message[]>([]);
  const [input,setInput] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [conversationId,setConversationId] = useState<number|undefined>();
  const [conversations,setConversations] = useState<ConversationItem[]>([]);
  const [theme,setTheme] = useState<"light"|"dark">("light");
  const [documents,setDocuments] = useState<UserDocument[]>([]);
  const [uploading,setUploading] = useState(false);
  const [selectedFiles,setSelectedFiles] = useState<File[]>([]);
  const [pendingAttachmentIds,setPendingAttachmentIds] = useState<number[]>([]);
  const [sidebarOpen,setSidebarOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function refreshWorkspace(accessToken: string) {
    const headers = { Authorization: "Bearer " + accessToken };
    const [docsRes, chatsRes] = await Promise.allSettled([
      fetchWithTimeout("/api/documents", { headers }, 8000),
      fetchWithTimeout("/api/conversations", { headers }, 8000),
    ]);
    if (docsRes.status === "fulfilled" && docsRes.value.ok) {
      try { setDocuments(await readApiResponse(docsRes.value)); } catch { setDocuments([]); }
    }
    if (chatsRes.status === "fulfilled" && chatsRes.value.ok) {
      try { setConversations(await readApiResponse(chatsRes.value)); } catch { setConversations([]); }
    }
  }

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      try {
        const params = new URLSearchParams(window.location.search);
        if (params.get("auth_error") === "google_cancelled") {
          setAuthError("Google sign-in was cancelled. You can try again whenever you're ready.");
          params.delete("auth_error");
          const query = params.toString();
          window.history.replaceState({}, document.title, window.location.pathname + (query ? "?" + query : ""));
        }
        const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
        const callbackToken = fragment.get("astra_token");
        if (callbackToken) {
          const callbackState = fragment.get("astra_state");
          const expectedState = sessionStorage.getItem("astra_oauth_state");
          window.history.replaceState({}, document.title, window.location.pathname + window.location.search);
          sessionStorage.removeItem("astra_oauth_state");
          if (!callbackState || !expectedState || callbackState !== expectedState) {
            setAuthError("Google sign-in could not be verified in this browser. Please try again.");
          } else {
            sessionStorage.setItem("astra_access_token", callbackToken);
          }
        }

        let savedToken = callbackToken || sessionStorage.getItem("astra_access_token");
        if (savedToken && active) {
          try {
            const check = await fetchWithTimeout("/api/auth/me", {
              headers: { Authorization: "Bearer " + savedToken },
            }, 8000);
            if (!check.ok) throw new Error("Saved session expired");
            sessionStorage.setItem("astra_access_token", savedToken);
            setIsGuest(Boolean(sessionStorage.getItem("astra_guest_token")));
            setToken(savedToken);
            await refreshWorkspace(savedToken);
            return;
          } catch {
            sessionStorage.removeItem("astra_access_token");
            sessionStorage.removeItem("astra_guest_token");
            savedToken = "";
          }
        }

        if (!active) return;
        // First-time visitors get an isolated guest workspace automatically.
        // Account sign-in remains optional; a failed bootstrap falls back to the sign-in screen.
        const guestResponse = await fetchWithTimeout("/api/auth/guest", { method: "POST" }, 12000);
        const guestData = await readApiResponse(guestResponse);
        if (!guestResponse.ok || !guestData.access_token) {
          throw new Error(guestData.detail || "Could not start a guest workspace");
        }
        if (!active) return;
        sessionStorage.setItem("astra_guest_token", guestData.access_token);
        sessionStorage.setItem("astra_access_token", guestData.access_token);
        setIsGuest(true);
        setToken(guestData.access_token);
        await refreshWorkspace(guestData.access_token);
      } catch (err) {
        if (active) setAuthError(err instanceof Error ? err.message : "Could not prepare your workspace");
      } finally {
        if (active) setAuthReady(true);
      }
    }
    restoreSession();
    return () => { active = false; };
  }, []);

  async function submitAuth(e: FormEvent) {
    e.preventDefault();
    if (!authEmail.trim() || !authPassword || authBusy) return;
    setAuthBusy(true); setAuthError("");
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const res = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: authEmail.trim(), password: authPassword }) });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Authentication failed");
      sessionStorage.setItem("astra_access_token", data.access_token);
      sessionStorage.removeItem("astra_guest_token");
      setIsGuest(false);
      setToken(data.access_token);
      await refreshWorkspace(data.access_token);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not sign in");
    } finally { setAuthBusy(false); }
  }

  async function signInWithGoogle() {
    if (authBusy) return;
    setAuthBusy(true); setAuthError("");
    try {
      const res = await fetch("/api/auth/google");
      const data = await readApiResponse(res);
      if (!res.ok || !data.authorization_url) throw new Error(data.detail || "Google sign-in is not configured yet");
      const state = new URL(data.authorization_url).searchParams.get("state");
      if (!state) throw new Error("Google returned an invalid sign-in request");
      sessionStorage.setItem("astra_oauth_state", state);
      window.location.assign(data.authorization_url);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not start Google sign-in");
      setAuthBusy(false);
    }
  }

  async function continueAsGuest() {
    if (authBusy) return;
    setAuthBusy(true); setAuthError("");
    try {
      const res = await fetch("/api/auth/guest", { method: "POST" });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Could not start a guest session");
      sessionStorage.setItem("astra_guest_token", data.access_token);
      sessionStorage.setItem("astra_access_token", data.access_token);
      setIsGuest(true);
      setToken(data.access_token);
      await refreshWorkspace(data.access_token);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not start a guest session");
    } finally { setAuthBusy(false); }
  }

  function signOut() {
    sessionStorage.removeItem("astra_access_token");
    sessionStorage.removeItem("astra_guest_token");
    setToken(""); setIsGuest(false); setMessages([]); setConversationId(undefined);
    setConversations([]); setDocuments([]); setPendingAttachmentIds([]);
    setSelectedFiles([]); setInput(""); setError("");
  }

  async function openConversation(id: number) {
    if (!token || busy) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/conversations/" + id + "/messages", {
        headers: { Authorization: "Bearer " + token },
      });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Could not load this conversation");
      setConversationId(id);
      setPendingAttachmentIds([]); setSelectedFiles([]);
      setMessages(Array.isArray(data) ? data.map((item: any) => ({ role: item.role, content: item.content, attachments: (item.attachment_ids || []).map((id: number) => documents.find(doc => doc.id === id)?.filename || ("File #" + id)) })) : []);
      setSidebarOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this conversation");
    } finally {
      setBusy(false);
    }
  }

  async function removeDocument(id: number) {
    const res = await fetch("/api/documents/"+id,{method:"DELETE",headers:{Authorization:"Bearer "+token}});
    if (res.ok) setDocuments(items=>items.filter(item=>item.id!==id));
  }

  async function send(e: FormEvent) {
    e.preventDefault(); if((!input.trim() && selectedFiles.length===0) || busy) return;
    const message=input.trim() || "Please review the attached file(s) and help me with them."; const filesToSend=[...selectedFiles];
    setInput(""); setSelectedFiles([]); setMessages(m=>[...m,{role:"user",content:message,attachments:filesToSend.map(file=>file.name)}]); setBusy(true); setUploading(filesToSend.length>0); setError("");
    let uploadedCount=0;
    try {
      const attachmentIds:number[]=[...pendingAttachmentIds];
      for (const file of filesToSend) { const form=new FormData(); form.append("file",file); const uploadRes=await fetch("/api/documents",{method:"POST",headers:{Authorization:"Bearer "+token},body:form}); const uploaded=await readApiResponse(uploadRes); if(!uploadRes.ok) throw new Error(uploaded.detail || ("Could not upload "+file.name)); attachmentIds.push(uploaded.id); uploadedCount+=1; setPendingAttachmentIds([...attachmentIds]); setDocuments(items=>[{id:uploaded.id,filename:uploaded.filename,file_type:uploaded.file_type,chunk_count:uploaded.chunk_count},...items]); }
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId,attachment_ids:attachmentIds})});
      const data=await readApiResponse(res); if(!res.ok) throw new Error(data.detail || "Request failed");
      setPendingAttachmentIds([]); setConversationId(data.conversation_id); setMessages(m=>[...m,{role:"assistant",content:data.response}]);
      try {
        const chatsRes = await fetch("/api/conversations", { headers: { Authorization: "Bearer " + token } });
        if (chatsRes.ok) setConversations(await readApiResponse(chatsRes));
      } catch {
        // A sidebar refresh must not turn a successful chat response into a failed send.
      }
    } catch(err) { setMessages(items=>items.length && items[items.length-1].role==="user" ? items.slice(0,-1) : items); setInput(message); setSelectedFiles(filesToSend.slice(uploadedCount)); setError(err instanceof Error ? err.message : "Something went wrong"); }
    finally { setBusy(false); setUploading(false); }
  }

  if (!authReady) return <main className="auth-screen"><div className="auth-card"><div className="auth-brand">✦ ASTRA<span>.AI</span></div><div className="auth-spinner"></div><p>Preparing your workspace…</p></div></main>;
  if (!token) return <main className="auth-screen"><div className="auth-card"><div className="auth-brand">✦ ASTRA<span>.AI</span></div><div className="auth-kicker">YOUR AI WORKSPACE</div><h1>{authMode === "login" ? "Welcome back" : "Create your account"}</h1><p className="auth-description">Sign in to continue your conversations, files, and personal workspace.</p><button className="google-auth-button" type="button" onClick={signInWithGoogle} disabled={authBusy}><span className="google-g">G</span>Continue with Google</button><div className="auth-divider"><span>or continue with email</span></div><form className="auth-form" onSubmit={submitAuth}><label>Email address<input type="email" autoComplete="email" required value={authEmail} onChange={e=>setAuthEmail(e.target.value)} placeholder="you@example.com"/></label><label>Password<input type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} minLength={authMode === "register" ? 10 : 1} required value={authPassword} onChange={e=>setAuthPassword(e.target.value)} placeholder={authMode === "register" ? "At least 10 characters" : "Your password"}/></label><button className="auth-submit" type="submit" disabled={authBusy}>{authBusy ? "Please wait…" : authMode === "login" ? "Sign in" : "Create account"}</button></form>{authError&&<p className="auth-error" role="alert">{authError}</p>}<p className="auth-switch">{authMode === "login" ? "New to Astra?" : "Already have an account?"} <button type="button" onClick={()=>{setAuthMode(mode=>mode==="login"?"register":"login");setAuthError("");}}>{authMode === "login" ? "Create an account" : "Sign in"}</button></p><button className="guest-auth-button" type="button" onClick={continueAsGuest} disabled={authBusy}>Continue as guest</button><p className="auth-terms">Your files and conversations stay in your own workspace.</p></div></main>;

  return <main className="astra-workspace" data-theme={theme}>
    <aside className={"workspace-sidebar"+(sidebarOpen?" is-open":"")}>
      <div className="sidebar-brand"><span className="brand-symbol">✦</span><span>ASTRA<span className="brand-accent">.AI</span></span></div>
      <button className="new-chat-button" type="button" onClick={()=>{setMessages([]);setConversationId(undefined);setPendingAttachmentIds([]);setSelectedFiles([]);setError("");setSidebarOpen(false);}}>＋ <span>New chat</span></button>

      <div className="sidebar-section chat-history-section">
        <div className="section-heading"><span>RECENT CHATS</span><span className="section-count">{conversations.length}</span></div>
        {conversations.length===0?<p className="sidebar-empty">Your conversations will appear here.</p>:<ul className="sidebar-list">{conversations.slice(0,12).map(chat=><li key={chat.id}><button type="button" className={"chat-history-item"+(conversationId===chat.id?" is-active":"")} onClick={()=>openConversation(chat.id)} disabled={busy}><span className="list-icon">◷</span><span className="list-text" title={chat.title}>{chat.title}</span></button></li>)}</ul>}
      </div>
      <div className="sidebar-section">
        <div className="section-heading"><span>YOUR FILES</span><span className="section-count">{documents.length}</span></div>
        {documents.length===0?<p className="sidebar-empty">PDF, DOCX, TXT and CSV files</p>:<ul className="sidebar-list file-items">{documents.map(doc=><li key={doc.id}><span className="list-icon">▤</span><span className="list-text" title={doc.filename}>{doc.filename}</span><button type="button" className="icon-action" onClick={()=>removeDocument(doc.id)} aria-label={"Delete "+doc.filename}>×</button></li>)}</ul>}
      </div>
      <div className="sidebar-footer"><span className="online-indicator"></span><span>{token?"Workspace ready":"Connecting to Astra…"}</span><span className="guest-label">{isGuest ? "GUEST" : "ACCOUNT"}</span></div>
    </aside>
    {sidebarOpen&&<button type="button" className="sidebar-backdrop" aria-label="Close sidebar" onClick={()=>setSidebarOpen(false)}/>}
    <section className="workspace-main">
      <header className="workspace-topbar"><div className="topbar-left"><button type="button" className="mobile-menu-button" onClick={()=>setSidebarOpen(v=>!v)} aria-label="Toggle workspace sidebar">☰</button><div><div className="topbar-title">Astra Assistant</div><div className="topbar-subtitle">Your personal AI workspace</div></div></div><div className="topbar-actions"><button type="button" className="signout-button" onClick={signOut}>Sign out</button><button type="button" className="theme-toggle" onClick={()=>setTheme(t=>t==="light"?"dark":"light")} aria-label={theme==="light"?"Switch to dark mode":"Switch to light mode"} title={theme==="light"?"Dark mode":"Light mode"}>{theme==="light"?"☾":"☀"}</button><div className="topbar-status"><span className="online-indicator"></span>{token?"Online":"Connecting…"}</div></div></header>
      <section className="conversation-scroll"><div className="conversation-inner">
        {messages.length===0?<div className="welcome-screen"><div className="welcome-mark">✦</div><div className="welcome-eyebrow">ONE ASSISTANT. MANY CAPABILITIES.</div><h1>What can I help you with?</h1><p className="welcome-description">Ask anything, work with your documents, explore ideas, or organize your day. Astra will take care of the right approach.</p><div className="starter-grid">
          <button type="button" onClick={()=>setInput("ابحث عن أحدث أخبار الذكاء الاصطناعي مع المصادر.")}><span className="starter-icon">⌕</span><span><strong>Research a topic</strong><small>Find information and sources</small></span><span className="starter-arrow">↗</span></button>
          <button type="button" onClick={()=>setInput("ساعدني في كتابة كود Python نظيف مع شرح الخطوات.")}><span className="starter-icon">⌘</span><span><strong>Write or debug code</strong><small>Build and solve technical problems</small></span><span className="starter-arrow">↗</span></button>
          <button type="button" onClick={()=>setInput("لخص المستندات المرفوعة واذكر أهم النقاط.")}><span className="starter-icon">▤</span><span><strong>Work with documents</strong><small>Ask questions about your files</small></span><span className="starter-arrow">↗</span></button>
          <button type="button" onClick={()=>setInput("ساعدني أنظم مهامي وأحدد الأولويات.")}><span className="starter-icon">✓</span><span><strong>Organize your work</strong><small>Plan tasks and next steps</small></span><span className="starter-arrow">↗</span></button>
        </div></div>:<div className="conversation-messages">{messages.map((m,i)=><article key={i} dir="auto" className={"conversation-message "+m.role}>{m.role==="assistant"&&<div className="assistant-avatar">✦</div>}<div className="message-bubble">{m.content}{m.attachments?.length ? <div className="message-attachments">{m.attachments.map((name,index)=><span key={index}>▤ {name}</span>)}</div> : null}</div></article>)}{busy&&<div className="conversation-message assistant"><div className="assistant-avatar">✦</div><div className="message-bubble typing-message"><i></i><i></i><i></i></div></div>}</div>}
      </div></section>
      <div className="composer-area">{error&&<div className="workspace-error" role="alert" dir="auto">{error}</div>}<form className="workspace-composer" onSubmit={send}><button className="composer-attach" type="button" title="Attach files" aria-label="Attach files" onClick={()=>fileInputRef.current?.click()} disabled={!token||busy||uploading}>＋</button><input ref={fileInputRef} className="composer-file-input" type="file" multiple accept=".pdf,.docx,.txt,.csv,.xlsx,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={e=>{const picked=Array.from(e.currentTarget.files||[]);if(picked.length){setSelectedFiles(items=>[...items,...picked].slice(0,10));setError(picked.length+selectedFiles.length>10?"You can attach up to 10 files per message.": "");}e.currentTarget.value="";}} disabled={!token||busy||uploading}/><input dir="auto" value={input} onChange={e=>setInput(e.target.value)} placeholder="Message Astra…" aria-label="Message Astra" disabled={!token||busy}/><button type="submit" disabled={busy||(!input.trim()&&selectedFiles.length===0)||!token} aria-label="Send message">{busy||uploading?"…":"↑"}</button></form>{selectedFiles.length>0&&<div className="composer-file-list">{selectedFiles.map((file,index)=><span key={`${file.name}-${index}`}>▤ {file.name}<button type="button" onClick={()=>setSelectedFiles(items=>items.filter((_,i)=>i!==index))} aria-label={`Remove ${file.name}`}>×</button></span>)}</div>}<div className="composer-caption">Astra can make mistakes. Check important information.</div></div>
    </section>
  </main>;
}
