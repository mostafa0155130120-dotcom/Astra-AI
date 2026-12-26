import { useState } from "react";
import { api, download, errorText } from "./client";
type Memory = { id: number; category: string; content: string };
export function MemorySettings({
  ar,
  enabled,
  toggle,
}: {
  ar: boolean;
  enabled: boolean;
  toggle: (v: boolean) => void;
}) {
  const [items, set] = useState<Memory[]>(),
    [error, warn] = useState("");
  const t = (en: string, arabic: string) => (ar ? arabic : en);
  async function refresh() {
    try {
      set(await api<Memory[]>("memories"));
      warn("");
    } catch (e) {
      warn(errorText(e));
    }
  }
  async function change(m: Memory, remove: boolean) {
    let content = m.content;
    if (remove) {
      if (!confirm(t("Delete this memory?", "أمسح المعلومة دي؟"))) return;
    } else {
      content =
        prompt(
          t("Edit saved information", "تعديل المعلومة"),
          m.content,
        )?.trim() || "";
      if (!content) return;
    }
    try {
      await api(
        "memories/" + m.id,
        remove ? "DELETE" : "PATCH",
        remove ? undefined : { category: m.category, content },
      );
      await refresh();
    } catch (e) {
      warn(errorText(e));
    }
  }
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open) refresh();
      }}
    >
      <summary>{t("Saved memories", "المعلومات المحفوظة")}</summary>
      <label>
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => toggle(e.target.checked)}
        />{" "}
        {t(
          "Use saved memories in answers on this device",
          "استخدم المعلومات المحفوظة في الردود على الجهاز ده",
        )}
      </label>
      <p>
        {t(
          "Explicit memory commands and chat history still work.",
          "أوامر الحفظ المباشرة وسجل المحادثة هيفضلوا شغالين.",
        )}
      </p>
      {error && <p role="alert">{error}</p>}
      {items?.length === 0 && (
        <p>{t("No saved memories", "مفيش معلومات محفوظة")}</p>
      )}
      {items?.map((m) => (
        <div key={m.id}>
          <p dir="auto">{m.content}</p>
          <button onClick={() => change(m, false)}>{t("Edit", "تعديل")}</button>
          <button onClick={() => change(m, true)}>{t("Delete", "حذف")}</button>
        </div>
      ))}
      {!!items?.length && (
        <button
          onClick={() =>
            download(
              "Astra-memories.json",
              JSON.stringify(items, null, 2),
              "application/json",
            )
          }
        >
          {t("Export memories", "تحميل المعلومات")}
        </button>
      )}
    </details>
  );
}
