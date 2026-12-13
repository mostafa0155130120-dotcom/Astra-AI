"use client";
import { FormEvent, useEffect, useState } from "react";

type Message = { role: "user" | "assistant"; content: string };
type UserDocument = { id: number; filename: string; file_type: string; chunk_count: number };
type TaskItem = { id: number; description: string; status: string; priority: number };
type MemoryItem = { id: number; category: string; content: string };
type GmailStatus = { connected: boolean; email: string | null };
type GmailStatus = { connected: boolean; email: string | null };
const agents = [
  { id: "auto", label: "✦ Auto", description: "Let Astra choose" },
  { id: "research", label: "⌕ Research", description: "Research and answers" },
  { id: "coding", label: "⌘ Coding", description: "Code and debugging" },
  { id: "rag", label: "▤ RAG", description: "Documents and knowledge" },
  { id: "task", label: "✓ Tasks", description: "Planning and tasks" },
  { id: "memory", label: "◉ Memory", description: "Personal memory" },
  { id: "email", label: "✉ Email", description: "Email assistance" },
  { id: "data_analyst", label: "▦ Data Analyst", description: "Data analysis" },
  { id: "browser", label: "◎ Browser", description: "Web browsing" },
] as const;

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
  const [token,setToken] = useState("");
  const [email,setEmail] = useState("");
  const [password,setPassword] = useState("");
  const [authMode,setAuthMode] = useState<"login"|"register">("register");
  const [messages,setMessages] = useState<Message[]>([]);
  const [input,setInput] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [conversationId,setConversationId] = useState<number|undefined>();
  const [selectedAgent,setSelectedAgent] = useState("auto");
  const [documents,setDocuments] = useState<UserDocument[]>([]);
  const [uploading,setUploading] = useState(false);
  const [documentNotice,setDocumentNotice] = useState("");
  const [tasks,setTasks] = useState<TaskItem[]>([]);
  const [taskDraft,setTaskDraft] = useState("");
  const [memories,setMemories] = useState<MemoryItem[]>([]);
  const [memoryDraft,setMemoryDraft] = useState("");
  const [gmailStatus,setGmailStatus] = useState<GmailStatus>({connected:false,email:null});
  const [gmailTo,setGmailTo] = useState("");
  const [gmailSubject,setGmailSubject] = useState("");
  const [gmailBody,setGmailBody] = useState("");
  const [gmailBusy,setGmailBusy] = useState(false);
  const [gmailNotice,setGmailNotice] = useState("");
  const [gmailStatus,setGmailStatus] = useState<GmailStatus>({connected:false,email:null});
  const [gmailTo,setGmailTo] = useState("");
  const [gmailSubject,setGmailSubject] = useState("");
  const [gmailBody,setGmailBody] = useState("");
  const [gmailBusy,setGmailBusy] = useState(false);
  const [gmailNotice,setGmailNotice] = useState("");

  async function refreshWorkspace(accessToken: string) {
    const headers = { Authorization: "Bearer " + accessToken };
    const [docsRes, tasksRes, memoriesRes, gmailRes] = await Promise.all([
      fetch("/api/documents", { headers }),
      fetch("/api/tasks", { headers }),
      fetch("/api/memories", { headers }),
      fetch("/api/integrations/gmail/status", { headers }),
    ]);
    if (docsRes.ok) setDocuments(await readApiResponse(docsRes));
    if (tasksRes.ok) setTasks(await readApiResponse(tasksRes));
    if (memoriesRes.ok) setMemories(await readApiResponse(memoriesRes));
    if (gmailRes.ok) setGmailStatus(await readApiResponse<GmailStatus>(gmailRes));
    if (gmailRes.ok) setGmailStatus(await readApiResponse<GmailStatus>(gmailRes));
  }

  useEffect(() => {
    let active = true;
    async function startGuestSession() {
      try {
        const savedToken = sessionStorage.getItem("astra_guest_token");
        if (savedToken) {
          const check = await fetch("/api/auth/me", { headers: { Authorization: "Bearer " + savedToken } });
          if (check.ok) {
            if (!active) return;
            setToken(savedToken);
            if (active) await refreshWorkspace(savedToken);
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
      setGmailStatus({connected:false,email:null}); setGmailNotice("Gmail disconnected.");
    } catch (err) { setGmailNotice(err instanceof Error ? err.message : "Could not disconnect Gmail"); }
    finally { setGmailBusy(false); }
  }

  async function sendGmail(e: FormEvent) {
    e.preventDefault();
    if (!token || !gmailTo.trim() || !gmailSubject.trim() || !gmailBody.trim()) return;
    if (!window.confirm("Send this email now from " + (gmailStatus.email || "your connected Gmail account") + " to " + gmailTo + "?")) return;
    setGmailBusy(true); setGmailNotice("");
    try {
      const res = await fetch("/api/integrations/gmail/send", {
        method:"POST",
        headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
        body:JSON.stringify({to:gmailTo.split(",").map(value=>value.trim()).filter(Boolean),subject:gmailSubject,body:gmailBody})
      });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Email could not be sent");
      setGmailNotice("Email sent successfully.");
      setGmailTo(""); setGmailSubject(""); setGmailBody("");
    } catch (err) { setGmailNotice(err instanceof Error ? err.message : "Email could not be sent"); }
    finally { setGmailBusy(false); }
  }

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
      setGmailStatus({connected:false,email:null}); setGmailNotice("Gmail disconnected.");
    } catch (err) { setGmailNotice(err instanceof Error ? err.message : "Could not disconnect Gmail"); }
    finally { setGmailBusy(false); }
  }

  async function sendGmail(e: FormEvent) {
    e.preventDefault();
    if (!token || !gmailTo.trim() || !gmailSubject.trim() || !gmailBody.trim()) return;
    if (!window.confirm("Send this email now from " + (gmailStatus.email || "your connected Gmail account") + " to " + gmailTo + "?")) return;
    setGmailBusy(true); setGmailNotice("");
    try {
      const res = await fetch("/api/integrations/gmail/send", {
        method:"POST",
        headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
        body:JSON.stringify({to:gmailTo.split(",").map(value=>value.trim()).filter(Boolean),subject:gmailSubject,body:gmailBody})
      });
      const data = await readApiResponse(res);
      if (!res.ok) throw new Error(data.detail || "Email could not be sent");
      setGmailNotice("Email sent successfully.");
      setGmailTo(""); setGmailSubject(""); setGmailBody("");
    } catch (err) { setGmailNotice(err instanceof Error ? err.message : "Email could not be sent"); }
    finally { setGmailBusy(false); }
  }

  async function authenticate(e: FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const res = await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,password})});
      const data = await readApiResponse(res);
      if(!res.ok) throw new Error(data.detail || (authMode === "register" ? "Could not create account" : "Invalid email or password"));
      sessionStorage.setItem("astra_guest_token", data.access_token);
      setToken(data.access_token);
      await refreshWorkspace(data.access_token);
    } catch(err) { setError(err instanceof Error ? err.message : "Authentication failed"); }
    finally { setBusy(false); }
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
      setSelectedAgent("rag");
      setDocumentNotice("تم رفع الملف وتجهيزه للبحث بنجاح.");
    } catch(err) {
      setDocumentNotice(err instanceof Error ? err.message : "تعذر رفع الملف");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function removeDocument(id: number) {
    const res = await fetch("/api/documents/"+id,{method:"DELETE",headers:{Authorization:"Bearer "+token}});
    if (res.ok) setDocuments(items=>items.filter(item=>item.id!==id));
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

  async function send(e: FormEvent) {
    e.preventDefault(); if(!input.trim() || busy) return;
    const message=input.trim(); setInput(""); setMessages(m=>[...m,{role:"user",content:message}]); setBusy(true); setError("");
    try {
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId,selected_agent:selectedAgent})});
      const data=await readApiResponse(res); if(!res.ok) throw new Error(data.detail || "Request failed");
      setConversationId(data.conversation_id); setMessages(m=>[...m,{role:"assistant",content:data.response}]);
    } catch(err) { setError(err instanceof Error ? err.message : "Something went wrong"); }
    finally { setBusy(false); }
  }

  const activeAgent = agents.find(a=>a.id===selectedAgent) ?? agents[0];

  return <main className="shell">
    <header className="top"><div className="brand">✦ ASTRA<span>.AI</span></div><div className="status">● SYSTEM ONLINE</div></header>
    <section className="hero"><div className="eyebrow">YOUR PERSONAL AI WORKSPACE</div><h1>One assistant.<br/><span style={{color:"#a69cff"}}>Infinite possibilities.</span></h1><p>Research, build, organize, and learn — all in one place.</p></section>
    <section className="layout">
      <aside className="sidebar"><div className="side-label">CHOOSE YOUR AGENT</div>{agents.map(a=><button type="button" key={a.id} aria-pressed={selectedAgent===a.id} title={a.description} onClick={()=>setSelectedAgent(a.id)} className={"agent "+(selectedAgent===a.id?"active":"")}>{a.label}</button>)}<div className="agent-note">Choose Auto to let Astra route each request, or select an agent manually.</div></aside>
      <section className="chat"><div className="chat-head"><strong>✦ Astra Assistant</strong><small>{token?"Workspace ready":"Connecting..." }</small></div>
        <form onSubmit={authenticate} style={{display:"flex",gap:8,flexWrap:"wrap",padding:"10px 16px",borderBottom:"1px solid rgba(255,255,255,.08)"}}>
          <input type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="Email" aria-label="Email" required style={{minWidth:150,flex:"1 1 150px",padding:9,borderRadius:8,background:"#171625",color:"white",border:"1px solid #343148"}} />
          <input type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="Password (10+ characters to register)" aria-label="Password" required minLength={authMode==="register"?10:1} style={{minWidth:180,flex:"2 1 180px",padding:9,borderRadius:8,background:"#171625",color:"white",border:"1px solid #343148"}} />
          <button type="submit" disabled={busy} style={{padding:"9px 14px",borderRadius:8,border:0,background:"#8175e8",color:"white",fontWeight:600}}>{authMode==="register"?"Create account":"Sign in"}</button>
          <button type="button" onClick={()=>setAuthMode(mode=>mode==="register"?"login":"register")} style={{padding:"9px 12px",borderRadius:8,border:"1px solid #343148",background:"transparent",color:"#c9c5df"}}>{authMode==="register"?"I have an account":"Create account"}</button>
        </form>
        {!token ? <div className="welcome"><div className="orb"/><h2>Starting your guest session...</h2><p>Astra is getting your workspace ready. No account or login required.</p></div> : <>
        <section style={{margin:"12px 16px",padding:14,borderRadius:12,border:"1px solid rgba(255,255,255,.1)",background:"rgba(255,255,255,.035)"}}>
          <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:10,flexWrap:"wrap"}}>
            <div><strong>Gmail integration</strong><div style={{fontSize:12,color:"#aaa6c2",marginTop:4}}>{gmailStatus.connected ? "Connected: "+gmailStatus.email : "Connect Gmail to send emails from Astra after confirmation."}</div></div>
            {gmailStatus.connected
              ? <button type="button" onClick={disconnectGmail} disabled={gmailBusy} style={{padding:"8px 12px",borderRadius:8,border:"1px solid #514b68",background:"transparent",color:"#ddd"}}>{gmailBusy?"Please wait...":"Disconnect"}</button>
              : <button type="button" onClick={connectGmail} disabled={gmailBusy} style={{padding:"8px 12px",borderRadius:8,border:0,background:"#8175e8",color:"white"}}>{gmailBusy?"Connecting...":"Connect Gmail"}</button>}
          </div>
          {gmailStatus.connected && <form onSubmit={sendGmail} style={{display:"grid",gap:8,marginTop:12}}>
            <input value={gmailTo} onChange={e=>setGmailTo(e.target.value)} placeholder="Recipient email(s), comma-separated" aria-label="Email recipients" type="text" required style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white"}} />
            <input value={gmailSubject} onChange={e=>setGmailSubject(e.target.value)} placeholder="Subject" aria-label="Email subject" required style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white"}} />
            <textarea value={gmailBody} onChange={e=>setGmailBody(e.target.value)} placeholder="Email body" aria-label="Email body" required rows={4} style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white",resize:"vertical"}} />
            <button type="submit" disabled={gmailBusy || !gmailTo.trim() || !gmailSubject.trim() || !gmailBody.trim()} style={{justifySelf:"start",padding:"9px 14px",borderRadius:8,border:0,background:"#8175e8",color:"white"}}>{gmailBusy?"Sending...":"Review & Send Email"}</button>
          </form>}
          {gmailNotice && <p role="status" style={{fontSize:12,color:"#c8c1ef",marginBottom:0}}>{gmailNotice}</p>}
        </section>
        <section style={{margin:"12px 16px",padding:14,borderRadius:12,border:"1px solid rgba(255,255,255,.1)",background:"rgba(255,255,255,.035)"}}>
          <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:10,flexWrap:"wrap"}}>
            <div><strong>Gmail integration</strong><div style={{fontSize:12,color:"#aaa6c2",marginTop:4}}>{gmailStatus.connected ? "Connected: "+gmailStatus.email : "Connect Gmail to send emails from Astra after confirmation."}</div></div>
            {gmailStatus.connected
              ? <button type="button" onClick={disconnectGmail} disabled={gmailBusy} style={{padding:"8px 12px",borderRadius:8,border:"1px solid #514b68",background:"transparent",color:"#ddd"}}>{gmailBusy?"Please wait...":"Disconnect"}</button>
              : <button type="button" onClick={connectGmail} disabled={gmailBusy} style={{padding:"8px 12px",borderRadius:8,border:0,background:"#8175e8",color:"white"}}>{gmailBusy?"Connecting...":"Connect Gmail"}</button>}
          </div>
          {gmailStatus.connected && <form onSubmit={sendGmail} style={{display:"grid",gap:8,marginTop:12}}>
            <input value={gmailTo} onChange={e=>setGmailTo(e.target.value)} placeholder="Recipient email(s), comma-separated" aria-label="Email recipients" type="text" required style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white"}} />
            <input value={gmailSubject} onChange={e=>setGmailSubject(e.target.value)} placeholder="Subject" aria-label="Email subject" required style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white"}} />
            <textarea value={gmailBody} onChange={e=>setGmailBody(e.target.value)} placeholder="Email body" aria-label="Email body" required rows={4} style={{padding:9,borderRadius:8,border:"1px solid #343148",background:"#171625",color:"white",resize:"vertical"}} />
            <button type="submit" disabled={gmailBusy || !gmailTo.trim() || !gmailSubject.trim() || !gmailBody.trim()} style={{justifySelf:"start",padding:"9px 14px",borderRadius:8,border:0,background:"#8175e8",color:"white"}}>{gmailBusy?"Sending...":"Review & Send Email"}</button>
          </form>}
          {gmailNotice && <p role="status" style={{fontSize:12,color:"#c8c1ef",marginBottom:0}}>{gmailNotice}</p>}
        </section>
        <section className="documents-panel">
          <div className="documents-heading"><strong>My Documents</strong><span>{documents.length} files</span></div>
          <label className="upload-control">
            <span>{uploading ? "Uploading..." : "＋ Upload PDF / DOCX / TXT / CSV / XLSX / XLSX"}</span>
            <input type="file" accept=".pdf,.docx,.txt,.csv,.xlsx,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={uploadDocument} disabled={uploading} />
          </label>
          <button type="button" className="summary-control" onClick={()=>{setSelectedAgent("rag");setInput("لخص المستندات المرفوعة، واذكر أهم الأفكار والمصادر.");}}>Summarize my documents</button>
          {documentNotice && <p className="document-notice" dir="auto">{documentNotice}</p>}
          {documents.length>0 && <ul className="document-list">{documents.map(doc=><li key={doc.id}><span title={doc.filename}>{doc.filename}</span><small>{doc.chunk_count} chunks</small><button type="button" onClick={()=>removeDocument(doc.id)} aria-label={"Delete "+doc.filename}>×</button></li>)}</ul>}
          <p className="document-hint">Files are private to this guest session. Maximum 10 MB per file. Scanned PDFs are not OCR-supported yet.</p>
        </section>
        <section style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:12,padding:"12px 16px",borderBottom:"1px solid rgba(255,255,255,.08)"}}>
          <div style={{background:"rgba(255,255,255,.035)",border:"1px solid rgba(255,255,255,.08)",borderRadius:12,padding:12}}>
            <div style={{display:"flex",justifyContent:"space-between",marginBottom:8}}><strong>Tasks</strong><small>{tasks.filter(t=>t.status!=="completed").length} pending</small></div>
            <form onSubmit={addTask} style={{display:"flex",gap:6}}>
              <input value={taskDraft} onChange={e=>setTaskDraft(e.target.value)} placeholder="Add a task..." aria-label="New task" style={{minWidth:0,flex:1,padding:8,borderRadius:7,border:"1px solid #343148",background:"#171625",color:"white"}} />
              <button disabled={!taskDraft.trim()} style={{padding:"8px 10px",borderRadius:7,border:0,background:"#8175e8",color:"white"}}>Add</button>
            </form>
            <ul style={{listStyle:"none",padding:0,margin:"8px 0 0",display:"grid",gap:6}}>
              {tasks.slice(0,5).map(task=><li key={task.id} style={{display:"flex",alignItems:"center",gap:7,fontSize:13}}><button type="button" onClick={()=>completeTask(task.id)} disabled={task.status==="completed"} aria-label={"Complete task "+task.id} style={{border:0,background:"transparent",color:task.status==="completed"?"#70c99b":"#b7b1d5",cursor:"pointer"}}>{task.status==="completed"?"✓":"○"}</button><span dir="auto" style={{textDecoration:task.status==="completed"?"line-through":"none",opacity:task.status==="completed" ? 0.55 : 1}}>{task.description}</span></li>)}
            </ul>
          </div>
          <div style={{background:"rgba(255,255,255,.035)",border:"1px solid rgba(255,255,255,.08)",borderRadius:12,padding:12}}>
            <div style={{display:"flex",justifyContent:"space-between",marginBottom:8}}><strong>Memory</strong><small>{memories.length} saved</small></div>
            <form onSubmit={addMemory} style={{display:"flex",gap:6}}>
              <input value={memoryDraft} onChange={e=>setMemoryDraft(e.target.value)} placeholder="Save something..." aria-label="New memory" style={{minWidth:0,flex:1,padding:8,borderRadius:7,border:"1px solid #343148",background:"#171625",color:"white"}} />
              <button disabled={!memoryDraft.trim()} style={{padding:"8px 10px",borderRadius:7,border:0,background:"#8175e8",color:"white"}}>Save</button>
            </form>
            <ul style={{listStyle:"none",padding:0,margin:"8px 0 0",display:"grid",gap:6}}>
              {memories.slice(0,4).map(memory=><li key={memory.id} style={{display:"flex",alignItems:"start",gap:7,fontSize:13}}><span dir="auto" style={{flex:1}}>{memory.content}</span><button type="button" onClick={()=>removeMemory(memory.id)} aria-label={"Delete memory "+memory.id} style={{border:0,background:"transparent",color:"#b7b1d5",cursor:"pointer"}}>×</button></li>)}
            </ul>
          </div>
        </section>
        <div className="selected-agent">Current agent: <strong>{activeAgent.label}</strong>{selectedAgent!=="auto"&&<span> · Manual mode</span>}</div>
        <div className="messages">{messages.length===0?<div className="welcome"><div className="orb"/><h2>What are we working on today?</h2><p>Ask a question, explore an idea, or get help with your next project.</p></div>:messages.map((m,i)=><div key={i} dir="auto" className={"msg "+m.role}>{m.content}</div>)}</div>
        <form className="composer" onSubmit={send}><input dir="auto" value={input} onChange={e=>setInput(e.target.value)} placeholder="Message Astra..." aria-label="Message Astra"/><button disabled={busy || !input.trim()}>{busy?"...":"Send ↑"}</button></form><div className="hint">Astra can make mistakes. Review important information.</div>
        </>}
        {error&&<div className="error" dir="auto">{error}</div>}
      </section>
    </section>
  </main>;
}
