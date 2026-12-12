"use client";
import { FormEvent, useState } from "react";

type Message = { role: "user" | "assistant"; content: string };
const agents = ["✦ Research","⌘ Coding","▤ RAG","✓ Tasks","◉ Memory","✉ Email","▦ Data Analyst","◎ Browser"];

export default function Home() {
  const [token,setToken] = useState("");
  const [email,setEmail] = useState("");
  const [password,setPassword] = useState("");
  const [messages,setMessages] = useState<Message[]>([]);
  const [input,setInput] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [conversationId,setConversationId] = useState<number|undefined>();

  async function authenticate(e: FormEvent) {
    e.preventDefault(); setError("");
    try {
      const res = await fetch("/api/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,password})});
      if(!res.ok) throw new Error("Login failed. Register through the API first, then sign in.");
      const data = await res.json(); setToken(data.access_token);
    } catch(err) { setError(err instanceof Error ? err.message : "Could not sign in"); }
  }

  async function send(e: FormEvent) {
    e.preventDefault(); if(!input.trim() || busy) return;
    const message=input.trim(); setInput(""); setMessages(m=>[...m,{role:"user",content:message}]); setBusy(true); setError("");
    try {
      const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({message,conversation_id:conversationId})});
      const data=await res.json(); if(!res.ok) throw new Error(data.detail || "Request failed");
      setConversationId(data.conversation_id); setMessages(m=>[...m,{role:"assistant",content:data.response}]);
    } catch(err) { setError(err instanceof Error ? err.message : "Something went wrong"); }
    finally { setBusy(false); }
  }

  return <main className="shell">
    <header className="top"><div className="brand">✦ ASTRA<span>.AI</span></div><div className="status">● SYSTEM ONLINE</div></header>
    <section className="hero"><div className="eyebrow">YOUR PERSONAL AI WORKSPACE</div><h1>One assistant.<br/><span style={{color:"#a69cff"}}>Infinite possibilities.</span></h1><p>Research, build, organize, and learn — all in one place.</p></section>
    <section className="layout">
      <aside className="sidebar"><div className="side-label">YOUR AGENTS</div>{agents.map((a,i)=><div key={a} className={"agent "+(i===0?"active":"")}>{a}</div>)}<div className="side-label" style={{marginTop:25}}>WORKSPACE</div><div className="agent">＋ New conversation</div></aside>
      <section className="chat"><div className="chat-head"><strong>✦ Astra Assistant</strong><small>{token?"Authenticated":"Preview mode"}</small></div>
        {!token ? <form className="welcome" onSubmit={authenticate}><div className="orb"/><h2>Welcome to your workspace</h2><p>Sign in to start chatting with your AI assistant. Create an account using the backend API, then use your credentials here.</p><input aria-label="Email" placeholder="Email address" type="email" required value={email} onChange={e=>setEmail(e.target.value)} style={{width:"100%",padding:12,marginBottom:10,borderRadius:10,border:"1px solid #303b56",background:"#0b1120",color:"white"}}/><input aria-label="Password" placeholder="Password" type="password" required value={password} onChange={e=>setPassword(e.target.value)} style={{width:"100%",padding:12,marginBottom:10,borderRadius:10,border:"1px solid #303b56",background:"#0b1120",color:"white"}}/><button type="submit" style={{width:"100%",padding:12,border:0,borderRadius:10,background:"#7569ed",color:"white",cursor:"pointer"}}>Sign in</button></form> : <>
        <div className="messages">{messages.length===0?<div className="welcome"><div className="orb"/><h2>What are we working on today?</h2><p>Ask a question, explore an idea, or get help with your next project.</p></div>:messages.map((m,i)=><div key={i} className={"msg "+m.role}>{m.content}</div>)}</div>
        <form className="composer" onSubmit={send}><input value={input} onChange={e=>setInput(e.target.value)} placeholder="Message Astra..." aria-label="Message Astra"/><button disabled={busy || !input.trim()}>{busy?"...":"Send ↑"}</button></form><div className="hint">Astra can make mistakes. Review important information.</div>
        </>}
        {error&&<div className="error">{error}</div>}
      </section>
    </section>
  </main>;
}
