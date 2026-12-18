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
      if (!res.ok) throw new Error(data.detail || "رابط إعادة التعيين غير صالح أو انتهت صلاحيته.");
      setNotice("تم تحديث كلمة المرور. ارجع إلى Astra وسجل الدخول.");
    } catch (err) { setError(err instanceof Error ? err.message : "تعذر تحديث كلمة المرور."); }
    finally { setBusy(false); }
  }
  return <main style={{minHeight:"100vh",display:"grid",placeItems:"center",padding:24,background:"#081319",color:"#effafa",fontFamily:"Arial,sans-serif"}}>
    <form onSubmit={submit} style={{width:"min(100%,440px)",display:"grid",gap:16,padding:28,border:"1px solid #29414b",borderRadius:18,background:"#101f27"}}>
      <div><p style={{color:"#5eead4",fontSize:11,letterSpacing:2}}>أمان حساب Astra</p><h1 style={{margin:"8px 0"}}>تعيين كلمة مرور جديدة</h1><p style={{color:"#9bb0b8",lineHeight:1.6}}>اختر كلمة مرور جديدة لحساب Astra.</p></div>
      <label style={{display:"grid",gap:8}}>كلمة المرور الجديدة<input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={10} maxLength={128} autoComplete="new-password" required style={{padding:13,borderRadius:9,border:"1px solid #304b55",background:"#0a171d",color:"#effafa"}} /></label>
      <button disabled={busy || !token} style={{padding:13,border:0,borderRadius:9,background:"#19b7a4",color:"#06211e",fontWeight:700,cursor:"pointer"}}>{busy ? "جاري التحديث…" : "تحديث كلمة المرور"}</button>
      {!token && <p role="alert" style={{color:"#fca5a5"}}>رابط إعادة التعيين مفقود أو غير صالح. اطلب رابطًا جديدًا من صفحة تسجيل الدخول.</p>}
      {error && <p role="alert" style={{color:"#fca5a5"}}>{error}</p>}{notice && <p role="status" style={{color:"#aaf4d8"}}>{notice}</p>}
      <a href="/" style={{color:"#82dccc",fontSize:13}}>العودة إلى Astra</a>
    </form>
  </main>;
}
