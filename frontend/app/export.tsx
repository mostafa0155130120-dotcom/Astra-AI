import { useState } from "react";
import { errorText, download } from "./client";

export function ExportMenu({ text, ar }: { text: string; ar: boolean }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function save(format: string) {
    if (format === "md") {
      download("Astra.md", text);
      return;
    }
    if (format === "pdf") {
      window.print();
      return;
    }
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/artifacts/export", {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-astra-request": "1" },
        body: JSON.stringify({ format, text }),
      });
      if (!r.ok) throw Error((await r.json()).detail || "Export failed");
      const url = URL.createObjectURL(await r.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "Astra." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div>
      <div className="chips">
        {["md", "docx", "xlsx", "csv", "pptx", "pdf"].map((fmt) => (
          <button key={fmt} disabled={busy} onClick={() => save(fmt)}>
            {fmt === "pdf"
              ? ar
                ? "طباعة / PDF"
                : "Print / PDF"
              : fmt.toUpperCase()}
          </button>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="printable" dir="auto">
        {text}
      </div>
    </div>
  );
}
