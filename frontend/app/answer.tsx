import { useState } from "react";
import { Analysis } from "./analysis";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import math from "remark-math";
import katex from "rehype-katex";
import {
  Copy,
  Download,
  BookOpen,
  ExternalLink,
  Check,
  FileText,
} from "lucide-react";
import { Message, download, api, errorText } from "./client";

export function Answer({
  m,
  ar,
  preview,
}: {
  m: Message;
  ar: boolean;
  preview: (title: string, text: string) => void;
}) {
  const [copied, setCopied] = useState(false),
    [error, setError] = useState("");
  const t = (a: string, b: string) => (ar ? b : a);
  const r = m.result,
    approval = r?.email_approval;
  async function show(id: number, name: string, page?: number) {
    try {
      const data = await api<{ chunks: { content: string }[] }>(
        "documents/" + id + "/chunks?limit=100" + (page ? "&page=" + page : ""),
      );
      preview(
        name + (page ? " · " + page : ""),
        data.chunks.map((x) => x.content).join("\n\n") ||
          t("No text available", "مفيش نص متاح"),
      );
    } catch (e) {
      setError(errorText(e));
    }
  }
  return (
    <div className="answer">
      <Markdown
        remarkPlugins={[gfm, math]}
        rehypePlugins={[katex]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          ),
          img: ({ alt }) => <span>{alt}</span>,
          pre: ({ children }) => (
            <div className="code" dir="ltr">
              <button
                onClick={(e) =>
                  navigator.clipboard
                    .writeText(
                      e.currentTarget.nextElementSibling?.textContent || "",
                    )
                    .catch(() => setError("Clipboard unavailable"))
                }
              >
                <Copy size={14} />
                {t("Copy code", "نسخ الكود")}
              </button>
              <pre>{children}</pre>
            </div>
          ),
          table: ({ children }) => (
            <div className="wide">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {m.content}
      </Markdown>
      {r?.tables?.map((table, i) => (
        <Analysis key={i} table={table} ar={ar} />
      ))}
      {r?.workflow_status === "partial" && (
        <p role="status">
          {t("Some steps did not finish.", "بعض الخطوات ما اكتملتش.")}
        </p>
      )}
      {!!(r?.web_sources?.length || r?.document_sources?.length) && (
        <details>
          <summary>{t("Sources", "المصادر")}</summary>
          {r?.web_sources?.map(
            (x, i) =>
              /^https?:\/\//.test(x.url) && (
                <a
                  className="source"
                  key={i}
                  href={x.url}
                  rel="noreferrer"
                  target="_blank"
                >
                  <ExternalLink size={14} /> [S{i + 1}] {x.title}{" "}
                  {x.status === "snippet_only" && t("(snippet)", "(مقتطف)")}
                </a>
              ),
          )}
          {r?.document_sources?.map((doc) => (
            <div className="chips" key={doc.document_id}>
              <FileText size={15} />
              {doc.filename}
              {(doc.page_numbers?.length ? doc.page_numbers : [0]).map((n) => (
                <button
                  key={n}
                  onClick={() => show(doc.document_id, doc.filename, n)}
                >
                  {n || t("Preview", "معاينة")}
                </button>
              ))}
            </div>
          ))}
        </details>
      )}
      {approval?.status === "pending" && (
        <div className="panel">
          <strong>{approval.subject}</strong>
          <p>{approval.to.join(", ")}</p>
          <p>{approval.body}</p>
          {["approve", "reject"].map((a) => (
            <button
              key={a}
              onClick={async () => {
                if (
                  a === "approve" &&
                  !confirm(t("Send this exact message?", "إرسال الرسالة دي؟"))
                )
                  return;
                try {
                  const result = await api<{ status: string }>(
                    "integrations/gmail/approvals/" +
                      approval.approval_id +
                      "/" +
                      a,
                    "POST",
                  );
                  setError(result.status);
                } catch (e) {
                  setError(errorText(e));
                }
              }}
            >
              {a === "approve"
                ? t("Approve send", "تأكيد الإرسال")
                : t("Reject", "رفض")}
            </button>
          ))}
        </div>
      )}
      {error && <div role="alert">{error}</div>}
      <div className="actions">
        <button
          aria-label={t("Copy answer", "نسخ")}
          onClick={() =>
            navigator.clipboard
              .writeText(m.content)
              .then(() => {
                setCopied(true);
                setTimeout(() => setCopied(false), 1600);
              })
              .catch(() => setError("Clipboard unavailable"))
          }
        >
          {copied ? <Check /> : <Copy />}
        </button>
        <button
          aria-label={t("Open editor", "تحرير")}
          onClick={() => preview("Astra", m.content)}
        >
          <BookOpen />
        </button>
        <button
          aria-label={t("Download Markdown", "تحميل")}
          onClick={() => download("Astra.md", m.content)}
        >
          <Download />
        </button>
      </div>
    </div>
  );
}
