import { useState } from "react";
import { api, google, errorText } from "./client";
import { Sparkles } from "lucide-react";

export function Auth({
  ready,
  ar,
  upgrade,
  back,
}: {
  ready: () => Promise<void>;
  ar: boolean;
  upgrade?: boolean;
  back?: () => void;
}) {
  const [reg, setReg] = useState(!!upgrade),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const t = (en: string, arabic: string) => (ar ? arabic : en);
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
      await ready();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="entry">
      <form
        className="login"
        onSubmit={(e) => {
          e.preventDefault();
          const form = Object.fromEntries(new FormData(e.currentTarget));
          run(() =>
            api(
              "auth/" + (upgrade ? "upgrade" : reg ? "register" : "login"),
              "POST",
              form,
            ),
          );
        }}
      >
        <div className="brand">
          <Sparkles /> Astra
        </div>
        <h1>
          {reg
            ? t("Create your account", "اعمل حساب")
            : t("Welcome back", "أهلًا بيك")}
        </h1>
        {upgrade ? (
          <p>
            {t(
              "Your current chats and files will stay in this account.",
              "محادثاتك وملفاتك هتفضل في الحساب ده.",
            )}
          </p>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => google().catch((e) => setError(errorText(e)))}
          >
            {t("Continue with Google", "الدخول بحساب Google")}
          </button>
        )}
        <label>
          {t("Email address", "البريد الإلكتروني")}
          <input
            name="email"
            type="email"
            dir="ltr"
            required
            autoComplete="email"
          />
        </label>
        <label>
          {t("Password", "كلمة المرور")}
          <input
            name="password"
            type="password"
            minLength={reg ? 10 : 1}
            maxLength={128}
            placeholder={
              reg ? t("At least 10 characters", "١٠ أحرف على الأقل") : ""
            }
            required
            autoComplete={reg ? "new-password" : "current-password"}
          />
        </label>
        {error && <div role="alert">{error}</div>}
        <button className="primary" disabled={busy}>
          {reg
            ? t("Create account", "إنشاء الحساب")
            : t("Sign in", "تسجيل الدخول")}
        </button>
        {!upgrade ? (
          <>
            <button
              className="plain"
              type="button"
              disabled={busy}
              onClick={() => setReg(!reg)}
            >
              {reg
                ? t("Sign in instead", "عندي حساب")
                : t("Create an account", "إنشاء حساب")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => run(() => api("auth/guest", "POST"))}
            >
              {t("Continue as guest", "الدخول كضيف")}
            </button>
          </>
        ) : (
          <button type="button" onClick={back}>
            {t("Cancel", "إلغاء")}
          </button>
        )}
      </form>
    </div>
  );
}
