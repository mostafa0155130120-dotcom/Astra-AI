"use client";
import { FormEvent, useEffect, useState } from "react";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setToken(new URLSearchParams(window.location.search).get("token") || ""); }, []);
  async function submit(e: FormEvent) {
    e.preventDefault(); setError(""); setNotice(""); setBusy(true);
    try {
      const res = await fetch("/api/auth/password/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token, password }) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "This reset link is invalid or expired.");
      setNotice("Password updated. You can now return to Astra and sign in.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not reset password."); }
    finally { setBusy(false); }
  }
  return <main style={{minHeight:"100vh",display:"grid",placeItems:"center",padding:24,background:"#081319",color:"#effafa",fontFamily:"Arial,sans-serif"}}>
    <form onSubmit={submit} style={{width:"min(100%,440px)",display:"grid",gap:16,padding:28,border:"1px solid #29414b",borderRadius:18,background:"#101f27"}}>
      <div><p style={{color:"#5eead4",fontSize:11,letterSpacing:2}}>ASTRA ACCOUNT SECURITY</p><h1 style={{margin:"8px 0"}}>Set a new password</h1><p style={{color:"#9bb0b8",lineHeight:1.6}}>Choose a new password for your Astra account.</p></div>
      <label style={{display:"grid",gap:8}}>New password<input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={10} maxLength={128} autoComplete="new-password" required style={{padding:13,borderRadius:9,border:"1px solid #304b55",background:"#0a171d",color:"#effafa"}} /></label>
      <button disabled={busy || !token} style={{padding:13,border:0,borderRadius:9,background:"#19b7a4",color:"#06211e",fontWeight:700,cursor:"pointer"}}>{busy ? "Updating…" : "Update password"}</button>
      {!token && <p role="alert" style={{color:"#fca5a5"}}>The reset link is missing or invalid. Request a new one from the sign-in page.</p>}
      {error && <p role="alert" style={{color:"#fca5a5"}}>{error}</p>}{notice && <p role="status" style={{color:"#aaf4d8"}}>{notice}</p>}
      <a href="/" style={{color:"#82dccc",fontSize:13}}>Back to Astra sign in</a>
    </form>
  </main>;
}