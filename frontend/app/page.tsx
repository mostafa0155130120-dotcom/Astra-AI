"use client";
import { FormEvent, useState } from "react";

type Message = { role: "user" | "assistant"; content: string };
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

  async function authenticate(e: FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const res = await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,password})});
      const data = await res.json();
      if(!res.ok) throw new Error(data.detail || (authMode === "register" ? "Could not create account" : "Invalid email or password"));
      setToken(data.access_token);
    } catch(err) { setError(err instanceof Error ? err.message : "Authentication failed"); }
    finally { setBusy(false); }
  }

  async function send(e: FormEvent) {
    e.preventDefault(); if(!input.trim() || busy) return;
    const message=input.trim(); setInput(""); setMessages(m=>[...m,{role:"user",content:message}]); setBusy(true); setError("");
    try {
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId,selected_agent:selectedAgent})});
      const data=await res.json(); if(!res.ok) throw new Error(data.detail || "Request failed");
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
      <section className="chat"><div className="chat-head"><strong>✦ Astra Assistant</strong><small>{token?"Authenticated":"Get started"}</small></div>
        {!token ? <form className="welcome" onSubmit={authenticate}><div className="orb"/><h2>{authMode==="register"?"Create your Astra account":"Welcome back"}</h2><p>{authMode==="register"?"Create an account to start using your personal AI workspace.":"Sign in to continue to your AI workspace."}</p><input aria-label="Email" placeholder="Email address" type="email" required value={email} onChange={e=>setEmail(e.target.value)} style={{width:"100%",padding:12,marginBottom:10,borderRadius:10,border:"1px solid #303b56",background:"#0b1120",color:"white"}}/><input aria-label="Password" placeholder={authMode==="register"?"Password (at least 10 characters)":"Password"} type="password" minLength={authMode==="register"?10:1} maxLength={128} required value={password} onChange={e=>setPassword(e.target.value)} style={{width:"100%",padding:12,marginBottom:10,borderRadius:10,border:"1px solid #303b56",background:"#0b1120",color:"white"}}/><button type="submit" disabled={busy} style={{width:"100%",padding:12,border:0,borderRadius:10,background:"#7569ed",color:"white",cursor:"pointer"}}>{busy?"Please wait...":authMode==="register"?"Create account":"Sign in"}</button><p style={{fontSize:12,marginTop:16}}>{authMode==="register"?"Already have an account?":"New to Astra?"} <button type="button" onClick={()=>{setAuthMode(authMode==="register"?"login":"register");setError("");}} style={{background:"none",border:0,color:"#b6adff",cursor:"pointer"}}>{authMode==="register"?"Sign in":"Create an account"}</button></p></form> : <>
        <div className="selected-agent">Current agent: <strong>{activeAgent.label}</strong>{selectedAgent!=="auto"&&<span> · Manual mode</span>}</div>
        <div className="messages">{messages.length===0?<div className="welcome"><div className="orb"/><h2>What are we working on today?</h2><p>Ask a question, explore an idea, or get help with your next project.</p></div>:messages.map((m,i)=><div key={i} dir="auto" className={"msg "+m.role}>{m.content}</div>)}</div>
        <form className="composer" onSubmit={send}><input dir="auto" value={input} onChange={e=>setInput(e.target.value)} placeholder="Message Astra..." aria-label="Message Astra"/><button disabled={busy || !input.trim()}>{busy?"...":"Send ↑"}</button></form><div className="hint">Astra can make mistakes. Review important information.</div>
        </>}
        {error&&<div className="error" dir="auto">{error}</div>}
      </section>
    </section>
  </main>;
}
