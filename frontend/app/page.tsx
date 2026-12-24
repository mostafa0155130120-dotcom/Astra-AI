"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
type Message = { role: "user" | "assistant"; content: string };
type Conversation = { id: number; title: string };
type UserDocument = { id: number; filename: string; file_type: string; chunk_count: number };
async function readApiResponse<T = any>(res: Response): Promise<T> {
  const raw = await res.text();
  try { return JSON.parse(raw) as T; }
  catch { throw new Error(`API returned a non-JSON response (HTTP ${res.status}): ${raw.trim().slice(0, 180) || "empty response"}`); }
}
export default function Home() {
  const [token,setToken]=useState("");
  const [messages,setMessages]=useState<Message[]>([]);
  const [input,setInput]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [conversationId,setConversationId]=useState<number>();
  const [conversations,setConversations]=useState<Conversation[]>([]);
  const [documents,setDocuments]=useState<UserDocument[]>([]);
  const [uploading,setUploading]=useState(false);
  const [notice,setNotice]=useState("");
  const [sidebarOpen,setSidebarOpen]=useState(false);
  const fileInput=useRef<HTMLInputElement>(null);
  const messagesEnd=useRef<HTMLDivElement>(null);
  async function refreshWorkspace(accessToken:string) {
    const headers={Authorization:"Bearer "+accessToken};
    const [chats,files]=await Promise.all([fetch("/api/conversations",{headers}),fetch("/api/documents",{headers})]);
    if(chats.ok)setConversations(await readApiResponse(chats));
    if(files.ok)setDocuments(await readApiResponse(files));
  }
  useEffect(()=>{
    let active=true;
    async function startGuestSession(){
      try{
        const saved=sessionStorage.getItem("astra_guest_token");
        if(saved){
          const check=await fetch("/api/auth/me",{headers:{Authorization:"Bearer "+saved}});
          if(check.ok){if(!active)return;setToken(saved);await refreshWorkspace(saved);return;}
          sessionStorage.removeItem("astra_guest_token");
        }
        const res=await fetch("/api/auth/guest",{method:"POST"});
        const data=await readApiResponse(res);
        if(!res.ok)throw new Error(data.detail||"Could not start a guest session");
        if(!active)return;
        sessionStorage.setItem("astra_guest_token",data.access_token);setToken(data.access_token);
        await refreshWorkspace(data.access_token);
      }catch(err){if(active)setError(err instanceof Error?err.message:"Could not start Astra");}
    }
    startGuestSession();return()=>{active=false;};
  },[]);
  useEffect(()=>{messagesEnd.current?.scrollIntoView({behavior:"smooth",block:"end"});},[messages,busy]);
  async function openConversation(id:number){
    if(!token||busy)return;setError("");
    try{
      const res=await fetch(`/api/conversations/${id}/messages`,{headers:{Authorization:"Bearer "+token}});
      const data=await readApiResponse(res);if(!res.ok)throw new Error(data.detail||"Could not load conversation");
      setConversationId(id);setMessages(data.map((m:Message)=>({role:m.role,content:m.content})));setSidebarOpen(false);
    }catch(err){setError(err instanceof Error?err.message:"Could not load conversation");}
  }
  function newConversation(){if(busy)return;setConversationId(undefined);setMessages([]);setInput("");setError("");setNotice("");setSidebarOpen(false);}
  async function uploadDocument(event:React.ChangeEvent<HTMLInputElement>){
    const file=event.target.files?.[0];if(!file||!token)return;
    const form=new FormData();form.append("file",file);setUploading(true);setNotice("");setError("");
    try{
      const res=await fetch("/api/documents",{method:"POST",headers:{Authorization:"Bearer "+token},body:form});
      const data=await readApiResponse(res);if(!res.ok)throw new Error(data.detail||"Upload failed");
      setDocuments(items=>[{id:data.id,filename:data.filename,file_type:data.file_type,chunk_count:data.chunk_count},...items]);
      setNotice(`Added ${data.filename}. Ask Astra anything about it.`);
    }catch(err){setError(err instanceof Error?err.message:"Could not upload file");}
    finally{setUploading(false);event.target.value="";}
  }
  async function removeDocument(id:number){
    if(!token)return;
    const res=await fetch("/api/documents/"+id,{method:"DELETE",headers:{Authorization:"Bearer "+token}});
    if(res.ok)setDocuments(items=>items.filter(item=>item.id!==id));
  }
  async function send(event:FormEvent){
    event.preventDefault();const message=input.trim();if(!message||!token||busy)return;
    setInput("");setMessages(items=>[...items,{role:"user",content:message}]);setBusy(true);setError("");
    try{
      // Internal agent routing stays on the server. The UI exposes one assistant, not implementation roles.
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId})});
      const data=await readApiResponse(res);if(!res.ok)throw new Error(data.detail||"Request failed");
      setConversationId(data.conversation_id);setMessages(items=>[...items,{role:"assistant",content:data.response}]);
      const chats=await fetch("/api/conversations",{headers:{Authorization:"Bearer "+token}});
      if(chats.ok)setConversations(await readApiResponse(chats));
    }catch(err){setError(err instanceof Error?err.message:"Something went wrong");}
    finally{setBusy(false);}
  }
  return <main className="app-shell">
    <aside className={`history-sidebar ${sidebarOpen?"open":""}`}>
      <div className="sidebar-brand">✦ ASTRA<span>.AI</span></div>
      <button className="new-chat" type="button" onClick={newConversation}>＋ New chat</button>
      <div className="history-label">RECENT CHATS</div>
      <nav className="conversation-list" aria-label="Recent conversations">
        {conversations.map(item=><button type="button" key={item.id} className={`conversation-link ${conversationId===item.id?"active":""}`} onClick={()=>openConversation(item.id)} title={item.title}><span>◷</span><span>{item.title||"New conversation"}</span></button>)}
        {conversations.length===0&&<p className="empty-history">Your conversations will appear here.</p>}
      </nav>
      <div className="sidebar-files">
        <div className="files-heading"><span>YOUR FILES</span><span>{documents.length}</span></div>
        <button type="button" className="upload-button" onClick={()=>fileInput.current?.click()} disabled={!token||uploading}>{uploading?"Uploading…":"＋ Add a file"}</button>
        <input ref={fileInput} className="hidden-file-input" type="file" accept=".pdf,.docx,.txt,.csv,application/pdf,text/plain,text/csv,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={uploadDocument}/>
        {documents.map(doc=><div className="file-row" key={doc.id}><span className="file-name" title={doc.filename}>▤ {doc.filename}</span><button type="button" onClick={()=>removeDocument(doc.id)} aria-label={`Remove ${doc.filename}`}>×</button></div>)}
        <p className="files-note">PDF, DOCX, TXT and CSV · up to 10 MB</p>
      </div>
      <div className="guest-status"><span className={token?"online-dot":"loading-dot"}/>{token?"Guest workspace":"Connecting…"}</div>
    </aside>
    <section className="chat-area">
      <header className="chat-topbar"><button className="mobile-menu" type="button" onClick={()=>setSidebarOpen(open=>!open)} aria-label="Toggle sidebar">☰</button><div className="topbar-title"><span className="brand-mark">✦</span><strong>Astra</strong><span className="topbar-subtitle">AI assistant</span></div><button className="topbar-new-chat" type="button" onClick={newConversation}>＋ New chat</button></header>
      <div className="conversation-stage">
        {messages.length===0?<div className="empty-state"><div className="astra-orb">✦</div><p className="welcome-kicker">YOUR AI WORKSPACE</p><h1>What can I help with?</h1><p className="welcome-copy">Ask anything. Research a topic, work with your files, write code, analyze data, or organize your tasks. Astra will handle the right tools in the background.</p><div className="suggestion-grid">{["Explain a difficult concept in simple terms.","Research the latest developments in AI.","Help me debug this code.","Summarize the file I uploaded."].map(prompt=><button type="button" key={prompt} onClick={()=>setInput(prompt)}>{prompt}<span>↗</span></button>)}</div></div>:<div className="message-list">
          {messages.map((m,i)=><article key={i} className={`message-row ${m.role}`}>{m.role==="assistant"&&<div className="assistant-avatar">✦</div>}<div className="message-content" dir="auto">{m.content}</div></article>)}
          {busy&&<div className="message-row assistant"><div className="assistant-avatar">✦</div><div className="typing-indicator"><i/><i/><i/></div></div>}<div ref={messagesEnd}/>
        </div>}
      </div>
      <div className="composer-wrap">{notice&&<div className="notice" role="status">{notice}</div>}{error&&<div className="error-message" role="alert">{error}</div>}
        <form className="message-composer" onSubmit={send}><button className="attach-button" type="button" onClick={()=>fileInput.current?.click()} disabled={!token||uploading} aria-label="Attach a file">＋</button><textarea value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();if(input.trim()&&!busy)e.currentTarget.form?.requestSubmit();}}} placeholder={token?"Message Astra…":"Starting your private guest workspace…"} aria-label="Message Astra" disabled={!token||busy} rows={1}/><button className="send-button" type="submit" disabled={!token||busy||!input.trim()} aria-label="Send message">{busy?"…":"↑"}</button></form>
        <p className="composer-disclaimer">Astra can make mistakes. Check important information.</p>
      </div>
    </section>
  </main>;
}
