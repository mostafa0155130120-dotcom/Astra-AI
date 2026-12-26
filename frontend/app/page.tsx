"use client";
import { useEffect, useRef, useState } from "react";
import {
  Sparkles,
  Plus,
  ArrowUp,
  X,
  Search,
  Sun,
  Moon,
  Menu,
  PanelLeft,
  Pencil,
  Trash2,
  Settings,
  Square,
  FileText,
  LogOut,
  Languages,
  Paperclip,
  RefreshCw,
  Mail,
  Download,
} from "lucide-react";
import {
  api,
  errorText,
  download,
  Chat,
  User,
  Result,
  Message,
  ApiError,
  FileInfo,
} from "./client";
import { MemorySettings } from "./memory";
import { Answer } from "./answer";
import { ExportMenu } from "./export";
import { Auth } from "./auth";

type Run = {
  status: string;
  conversation_id: number;
  partial: string;
  result?: Result;
};
type Pending = {
  use_memory?: boolean;
  key: string;
  message: string;
  conversation_id?: number;
  attachment_ids: number[];
  files: string[];
};
type MailStatus = {
  connected: boolean;
  email?: string;
  needs_reconnect?: boolean;
};
const delay = (ms: number) =>
  new Promise<void>((resolve) => setTimeout(resolve, ms));
let exchange: Promise<unknown> | undefined;

export default function Home() {
  const [ar, setAr] = useState(false),
    [dark, setDark] = useState(false),
    [ready, setReady] = useState(false);
  const [user, setUser] = useState<User>(),
    [upgrade, setUpgrade] = useState(false),
    [err, setErr] = useState("");
  const t = (en: string, arabic: string) => (ar ? arabic : en);
  async function me() {
    setUser(await api<User>("auth/me"));
    setUpgrade(false);
  }
  useEffect(() => {
    const saved = localStorage.getItem("locale");
    setAr(saved ? saved === "ar" : navigator.language.startsWith("ar"));
    setDark(
      localStorage.getItem("theme")
        ? localStorage.getItem("theme") === "dark"
        : matchMedia("(prefers-color-scheme:dark)").matches,
    );
    const fragment = new URLSearchParams(location.hash.slice(1));
    const ticket = fragment.get("astra_ticket"),
      state = fragment.get("astra_state");
    if (ticket || fragment.has("astra_token")) {
      history.replaceState({}, "", location.pathname);
      exchange =
        ticket && state
          ? api("auth/exchange", "POST", { ticket, state })
          : Promise.reject(new Error("Invalid sign-in link"));
    }
    if (location.search.includes("auth_error")) {
      setErr("Google sign-in cancelled");
      history.replaceState({}, "", location.pathname);
    }
    let active = true;
    (async () => {
      try {
        await exchange;
        if (active) await me();
      } catch (e) {
        if (
          active &&
          (!(e instanceof ApiError) || e.status !== 401 || exchange)
        )
          setErr(errorText(e));
      } finally {
        if (active) setReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    document.documentElement.lang = ar ? "ar" : "en";
    document.documentElement.dir = ar ? "rtl" : "ltr";
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark, ar]);
  const controls = (
    <>
      <button
        title={t("Language", "اللغة")}
        onClick={() => {
          setAr(!ar);
          localStorage.setItem("locale", ar ? "en" : "ar");
        }}
      >
        <Languages />
        {ar ? "EN" : "عربي"}
      </button>
      <button
        aria-label={t("Toggle theme", "الوضع الليلي")}
        onClick={() => {
          setDark(!dark);
          localStorage.setItem("theme", dark ? "light" : "dark");
        }}
      >
        {dark ? <Sun /> : <Moon />}
      </button>
    </>
  );
  if (!ready)
    return (
      <div className="entry">
        <Sparkles />
      </div>
    );
  if (!user || upgrade)
    return (
      <main>
        <div className="switches">{controls}</div>
        {err && <div role="alert">{err}</div>}
        <Auth
          ar={ar}
          ready={me}
          upgrade={upgrade}
          back={() => setUpgrade(false)}
        />
      </main>
    );
  return (
    <Workspace
      key={user.id + String(user.guest)}
      ar={ar}
      user={user}
      controls={controls}
      upgrade={() => setUpgrade(true)}
      signout={() => setUser(undefined)}
    />
  );
}

function Workspace({
  ar,
  user,
  controls,
  upgrade,
  signout,
}: {
  ar: boolean;
  user: User;
  controls: React.ReactNode;
  upgrade: () => void;
  signout: () => void;
}) {
  const t = (en: string, arabic: string) => (ar ? arabic : en);
  const [chats, setChats] = useState<Chat[]>([]),
    [docs, setDocs] = useState<FileInfo[]>([]),
    [query, setQuery] = useState("");
  const [open, setOpen] = useState(false),
    [collapsed, setCollapsed] = useState(false),
    [settings, setSettings] = useState(false);
  const [mail, setMail] = useState<MailStatus>(),
    [text, setText] = useState(""),
    [files, setFiles] = useState<File[]>([]);
  const [attached, setAttached] = useState<FileInfo[]>([]),
    [messages, setMessages] = useState<Message[]>([]),
    [id, setId] = useState<number>();
  const [busy, setBusy] = useState(false),
    [partial, setPartial] = useState(""),
    [stage, setStage] = useState(""),
    [error, setError] = useState("");
  const [preview, setPreview] = useState<{ title: string; text: string }>(),
    [retry, setRetry] = useState<Pending>();
  const key = useRef(""),
    picker = useRef<HTMLInputElement>(null),
    area = useRef<HTMLTextAreaElement>(null),
    scroll = useRef<HTMLDivElement>(null);
  const memoryKey = "astra:memory:" + user.id;
  const [personalize, toggleMemory] = useState(
    () => localStorage.getItem(memoryKey) !== "off",
  );
  const pendingKey = "pending:" + user.id,
    drafts = "draft:" + user.id + ":";
  const alive = useRef(true),
    pin = useRef(true);
  function warn(e: unknown) {
    setError(errorText(e));
  }
  function refresh() {
    api<FileInfo[]>("documents").then(setDocs).catch(warn);
    api<Chat[]>("conversations?q=" + encodeURIComponent(query))
      .then(setChats)
      .catch(warn);
  }
  useEffect(() => {
    const c = new AbortController();
    const timer = setTimeout(
      () =>
        api<Chat[]>(
          "conversations?q=" + encodeURIComponent(query),
          "GET",
          undefined,
          c.signal,
        )
          .then(setChats)
          .catch((e) => {
            if (!c.signal.aborted) warn(e);
          }),
      240,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [query]);
  useEffect(() => {
    alive.current = true;
    refresh();
    const pending = sessionStorage.getItem(pendingKey);
    if (pending) {
      const req: Pending = JSON.parse(pending);
      setMessages([{ role: "user", content: req.message, files: req.files }]);
      setBusy(true);
      key.current = req.key;
      if (req.conversation_id) {
        setId(req.conversation_id);
        api<Message[]>("conversations/" + req.conversation_id + "/messages")
          .then((rows) => {
            if (key.current !== req.key) return;
            const pendingMessage = {
              role: "user" as const,
              content: req.message,
              files: req.files,
            };
            const last = rows.at(-1);
            if (last?.role === "user" && last.content === req.message)
              setMessages(rows);
            else if (
              last?.role !== "assistant" ||
              rows.at(-2)?.content !== req.message
            )
              setMessages([...rows, pendingMessage]);
            else setMessages(rows.slice(0, -1));
          })
          .catch(warn)
          .finally(() => {
            if (key.current === req.key) watch(req);
          });
      } else watch(req);
    } else setText(sessionStorage.getItem(drafts + "new") || "");
    return () => {
      alive.current = false;
      key.current = "";
    };
  }, []);
  useEffect(() => {
    if (pin.current && scroll.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [messages, partial, stage]);
  useEffect(() => {
    if (area.current) {
      area.current.style.height = "auto";
      area.current.style.height =
        Math.min(180, area.current.scrollHeight) + "px";
    }
  }, [text]);
  useEffect(() => {
    const dialog = document.querySelector<HTMLElement>("[role=dialog]");
    const previous = document.activeElement as HTMLElement | null;
    const focusable = () =>
      Array.from(
        dialog?.querySelectorAll<HTMLElement>(
          "button:enabled,input:enabled,textarea,summary",
        ) ?? [],
      ).filter((x) => x.getClientRects().length > 0);
    if (dialog) focusable()[0]?.focus();
    const escape = (e: KeyboardEvent) => {
      if (dialog && e.key === "Tab") {
        const list = focusable(),
          first = list[0],
          last = list[list.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
      if (e.key === "Escape") {
        setPreview(undefined);
        setOpen(false);
        setSettings(false);
      }
    };
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("keydown", escape);
      if (dialog) previous?.focus();
    };
  }, [settings, !!preview]);
  function draft(s: string) {
    setText(s);
    sessionStorage.setItem(drafts + (id ?? "new"), s);
  }
  function reset() {
    setError("");
    setRetry(undefined);
    setFiles([]);
    setAttached([]);
    setPartial("");
    setPreview(undefined);
    setOpen(false);
    pin.current = true;
  }
  async function select(chat?: number) {
    if (busy) return;
    reset();
    setBusy(true);
    try {
      const rows = chat
        ? await api<Message[]>("conversations/" + chat + "/messages")
        : [];
      setId(chat);
      setMessages(rows);
      setText(sessionStorage.getItem(drafts + (chat ?? "new")) || "");
    } catch (e) {
      warn(e);
    } finally {
      setBusy(false);
    }
  }
  function finish(req: Pending, r: Result) {
    if (req.key !== key.current || !alive.current) return;
    stream.current?.close();
    key.current = "";
    sessionStorage.removeItem(pendingKey);
    setBusy(false);
    setPartial("");
    setStage("");
    setId(r.conversation_id);
    setRetry(undefined);
    setMessages((m) => [
      ...m,
      { role: "assistant", content: r.response, result: r },
    ]);
    refresh();
  }
  function fail(req: Pending, e: unknown, uncertain = false) {
    if (req.key !== key.current) return;
    stream.current?.close();
    key.current = "";
    setBusy(false);
    setStage("");
    setPartial("");
    if (e instanceof ApiError && e.status === 503 && ar)
      setError("النموذج مش متاح حاليًا. جرّب تاني بعد التحقق من إعداداته.");
    else warn(e);
    sessionStorage.removeItem(pendingKey);
    setRetry(uncertain ? req : { ...req, key: crypto.randomUUID() });
  }
  const stream = useRef<EventSource | null>(null);
  useEffect(
    () => () => {
      stream.current?.close();
    },
    [],
  );
  async function watch(req: Pending) {
    stream.current?.close();
    if (typeof EventSource === "undefined") return poll(req);
    const source = new EventSource("/api/runs/" + req.key + "/events");
    stream.current = source;
    source.onmessage = (event) => {
      if (key.current !== req.key) {
        source.close();
        return;
      }
      const s: Run = JSON.parse(event.data);
      setId(s.conversation_id);
      if (s.result) {
        source.close();
        finish(req, s.result);
        return;
      }
      if (s.status !== "running") {
        source.close();
        fail(
          { ...req, conversation_id: s.conversation_id },
          new Error(
            s.status === "failed"
              ? t(
                  "Could not complete this request.",
                  "الطلب ما اكتملش. جرّب تاني.",
                )
              : s.status,
          ),
        );
        return;
      }
      setPartial(s.partial);
    };
    source.onerror = () => {
      source.close();
      if (key.current === req.key) poll(req);
    };
  }
  async function poll(req: Pending) {
    let misses = 0;
    while (key.current === req.key && alive.current) {
      await delay(850);
      if (key.current !== req.key) return;
      try {
        const s = await api<Run>("runs/" + req.key);
        if (key.current !== req.key) return;
        misses = 0;
        setId(s.conversation_id);
        if (s.result) {
          finish(req, s.result);
          return;
        }
        if (s.status !== "running") {
          fail(
            { ...req, conversation_id: s.conversation_id },
            new Error(
              s.status === "failed"
                ? t(
                    "Could not complete this request.",
                    "الطلب ما اكتملش. جرّب تاني.",
                  )
                : s.status,
            ),
          );
          return;
        }
        setPartial(s.partial);
      } catch (e) {
        if (++misses > 12) {
          fail(req, e, true);
          return;
        }
      }
    }
  }
  async function send(req: Pending) {
    key.current = req.key;
    setBusy(true);
    setError("");
    setRetry(undefined);
    setStage(t("Working…", "بجهز الرد…"));
    pin.current = true;
    sessionStorage.setItem(pendingKey, JSON.stringify(req));
    watch(req);
    try {
      const r = await api<Result>("chat", "POST", {
        message: req.message,
        attachment_ids: req.attachment_ids,
        conversation_id: req.conversation_id,
        client_message_id: req.key,
        use_memory: req.use_memory ?? true,
      });
      finish(req, r);
    } catch (e) {
      if (key.current !== req.key) return;
      try {
        const s = await api<Run>("runs/" + req.key);
        if (s.result) {
          finish(req, s.result);
          return;
        }
        if (s.status === "running") return;
        setId(s.conversation_id);
        fail({ ...req, conversation_id: s.conversation_id }, e);
      } catch {
        fail(req, e, true);
      }
    }
  }
  async function submit() {
    if (busy || (!text.trim() && !files.length && !attached.length)) return;
    setError("");
    setBusy(true);
    const uploaded = [...attached];
    try {
      for (const f of files) {
        setStage(t("Uploading ", "جاري رفع ") + f.name);
        const fd = new FormData();
        fd.append("file", f);
        const doc = await api<FileInfo>("documents", "POST", fd);
        uploaded.push(doc);
        setAttached([...uploaded]);
        setFiles((items) => items.slice(1));
      }
      const message =
        text.trim() || t("Explain the attached file", "اشرحلي الملف ده");
      const req = {
        key: crypto.randomUUID(),
        use_memory: personalize,
        message,
        conversation_id: id,
        attachment_ids: uploaded.map((f) => f.id),
        files: uploaded.map((f) => f.filename),
      };
      setMessages((m) => [
        ...m,
        { role: "user", content: message, files: req.files },
      ]);
      draft("");
      setAttached([]);
      await send(req);
    } catch (e) {
      warn(e);
      setBusy(false);
      setStage("");
    }
  }
  function addFiles(list: FileList | null) {
    if (!list || busy) return;
    const picked = Array.from(list);
    if (
      picked.length + files.length + attached.length > 10 ||
      picked.some(
        (f) =>
          !f.size ||
          f.size > 10485760 ||
          !/[.](pdf|docx|pptx|json|txt|xlsx|csv|md|png|jpe?g)$/i.test(f.name),
      )
    ) {
      setError(
        t(
          "Choose up to 10 supported files, up to 10 MB each.",
          "اختار لحد ١٠ ملفات مدعومة، بحد أقصى ١٠ ميجا للملف.",
        ),
      );
      return;
    }
    setFiles((prev) => [...prev, ...picked]);
    setError("");
  }
  function edit(title: string, content: string) {
    setPreview({ title, text: content });
  }
  async function manage(chat: Chat, del: boolean) {
    const title = del
      ? ""
      : prompt(t("Rename chat", "اسم المحادثة"), chat.title)?.trim();
    if (
      del ? !confirm(t("Delete this conversation?", "مسح المحادثة؟")) : !title
    )
      return;
    await api(
      "conversations/" +
        chat.id +
        (del ? "" : "?title=" + encodeURIComponent(title!)),
      del ? "DELETE" : "PATCH",
    );
    if (del && chat.id === id) await select();
    refresh();
  }
  async function mailStatus() {
    setMail(await api<MailStatus>("integrations/gmail/status"));
  }
  return (
    <main
      className={
        "shell" + (open ? " opened" : "") + (collapsed ? " collapsed" : "")
      }
    >
      {open && (
        <button
          className="scrim"
          aria-label="Close"
          onClick={() => setOpen(false)}
        />
      )}
      <aside>
        <div className="brand">
          <Sparkles /> Astra
          <button className="mobile" onClick={() => setOpen(false)}>
            <X />
          </button>
        </div>
        <button className="primary" disabled={busy} onClick={() => select()}>
          <Plus />
          {t("New chat", "محادثة جديدة")}
        </button>
        <label className="search">
          <Search />
          <input
            aria-label={t("Search", "بحث")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("Search chats", "بحث في المحادثات")}
          />
        </label>
        <small>{t("Conversations", "المحادثات")}</small>
        <nav>
          {chats.map((c) => (
            <div key={c.id} className={id === c.id ? "current" : ""}>
              <button disabled={busy} dir="auto" onClick={() => select(c.id)}>
                {c.title}
              </button>
              <button
                disabled={busy}
                aria-label={t("Rename", "تعديل")}
                onClick={() => manage(c, false).catch(warn)}
              >
                <Pencil />
              </button>
              <button
                disabled={busy}
                aria-label={t("Delete", "حذف")}
                onClick={() => manage(c, true).catch(warn)}
              >
                <Trash2 />
              </button>
            </div>
          ))}
        </nav>
        <button
          className="profile"
          disabled={busy}
          onClick={() => {
            setSettings(true);
            setOpen(false);
            mailStatus().catch(warn);
          }}
        >
          <Settings />
          <span>
            {user.guest ? t("Guest workspace", "مساحة الضيف") : user.email}
          </span>
        </button>
      </aside>
      <section className="main">
        <header>
          <button
            className="mobile"
            aria-label="Menu"
            onClick={() => setOpen(true)}
          >
            <Menu />
          </button>
          <button
            className="desktop"
            aria-label="Toggle sidebar"
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeft />
          </button>
          <strong dir="auto">
            {chats.find((c) => c.id === id)?.title || "Astra"}
          </strong>
          {controls}
        </header>
        <div
          className="scroll"
          ref={scroll}
          onScroll={(e) => {
            const el = e.currentTarget;
            pin.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 100;
          }}
        >
          <section className="thread">
            {messages.length === 0 ? (
              <div className="intro">
                <Sparkles size={38} />
                <h1>{t("What can I help you with?", "أقدر أساعدك في إيه؟")}</h1>
                <div className="chips">
                  {[
                    [t("Explain a file", "اشرح ملف"), ""],
                    [
                      t("Research", "ابحث"),
                      t(
                        "Search for recent sources on ",
                        "ابحث عن أحدث المصادر عن ",
                      ),
                    ],
                    [
                      t("Debug code", "راجع كود"),
                      t("Help me debug this code:\n", "راجع الكود ده معايا\n"),
                    ],
                  ].map(([label, prompt]) => (
                    <button
                      key={label}
                      disabled={busy}
                      onClick={() => {
                        if (!prompt) picker.current?.click();
                        else {
                          draft(prompt);
                          area.current?.focus();
                        }
                      }}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, i) => (
                <article key={i} className={m.role} dir="auto">
                  {m.role === "user" ? (
                    <>
                      <div>{m.content}</div>
                      {(
                        m.files ||
                        m.attachment_ids?.map(
                          (n) =>
                            docs.find((f) => f.id === n)?.filename || "#" + n,
                        )
                      )?.map((name, j) => (
                        <small key={j}>
                          <FileText />
                          {name}
                        </small>
                      ))}
                      <button
                        aria-label="Edit"
                        disabled={busy}
                        onClick={() => {
                          draft(m.content);
                          area.current?.focus();
                        }}
                      >
                        <Pencil />
                      </button>
                    </>
                  ) : (
                    <Answer m={m} ar={ar} preview={edit} />
                  )}
                </article>
              ))
            )}
            {busy && (
              <div className="working" role="status" dir="auto">
                {partial || stage || t("Loading…", "جاري التحميل…")}
              </div>
            )}
          </section>
        </div>
        <footer
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            addFiles(e.dataTransfer.files);
          }}
        >
          {error && (
            <div role="alert">
              {error}
              {retry && (
                <button disabled={busy} onClick={() => send(retry)}>
                  <RefreshCw />
                  {t("Retry", "جرّب تاني")}
                </button>
              )}
            </div>
          )}
          <div className="composer">
            <div className="chips">
              {attached.map((f) => (
                <button
                  key={f.id}
                  disabled={busy}
                  onClick={() =>
                    setAttached((x) => x.filter((d) => d.id !== f.id))
                  }
                >
                  {f.filename}
                  <X />
                </button>
              ))}
              {files.map((f, i) => (
                <button
                  disabled={busy}
                  key={i}
                  onClick={() =>
                    setFiles((items) => items.filter((_, j) => j !== i))
                  }
                >
                  {f.name}
                  <X />
                </button>
              ))}
            </div>
            <textarea
              ref={area}
              rows={1}
              dir="auto"
              disabled={busy}
              aria-label="Message Astra"
              placeholder={t("Message Astra…", "اكتب رسالتك…")}
              value={text}
              onPaste={(e) => {
                if (e.clipboardData.files.length)
                  addFiles(e.clipboardData.files);
              }}
              onChange={(e) => draft(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  submit();
                }
              }}
            />
            <div className="bar">
              <input
                hidden
                ref={picker}
                type="file"
                multiple
                accept=".pptx,.json,.pdf,.docx,.txt,.csv,.xlsx,.md,.jpg,.jpeg,.png"
                onChange={(e) => {
                  addFiles(e.target.files);
                  e.target.value = "";
                }}
              />
              <button
                disabled={busy}
                aria-label="Attach"
                onClick={() => picker.current?.click()}
              >
                <Paperclip />
                {t("Attach", "إرفاق")}
              </button>
              {busy && key.current ? (
                <button
                  className="primary"
                  aria-label="Stop"
                  onClick={() =>
                    api("runs/" + key.current, "DELETE").catch(warn)
                  }
                >
                  <Square />
                </button>
              ) : (
                <button
                  className="primary"
                  aria-label="Send"
                  disabled={
                    busy || (!text.trim() && !files.length && !attached.length)
                  }
                  onClick={submit}
                >
                  <ArrowUp />
                </button>
              )}
            </div>
          </div>
        </footer>
      </section>
      {settings && (
        <div className="overlay">
          <section
            role="dialog"
            aria-label={t("Settings", "الإعدادات")}
            aria-modal="true"
            className="panel"
          >
            <button onClick={() => setSettings(false)} aria-label="Close">
              <X />
            </button>
            <h2>{t("Settings", "الإعدادات")}</h2>
            {user.guest && (
              <button className="primary" onClick={upgrade}>
                {t(
                  "Keep chats and create account",
                  "احفظ المحادثات واعمل حساب",
                )}
              </button>
            )}
            {!user.guest && (
              <>
                <h3>Gmail</h3>
                <p>{mail?.email}</p>
                <button
                  onClick={async () => {
                    try {
                      if (mail?.connected && !mail.needs_reconnect) {
                        await api("integrations/gmail", "DELETE");
                        await mailStatus();
                      } else
                        location.assign(
                          (
                            await api<{ authorization_url: string }>(
                              "integrations/gmail/connect",
                              "POST",
                            )
                          ).authorization_url,
                        );
                    } catch (e) {
                      warn(e);
                      setSettings(false);
                    }
                  }}
                >
                  <Mail />
                  {mail?.connected && !mail.needs_reconnect
                    ? t("Disconnect", "فصل الحساب")
                    : t("Connect read-only", "ربط للقراءة فقط")}
                </button>
              </>
            )}
            <MemorySettings
              ar={ar}
              enabled={personalize}
              toggle={(v) => {
                toggleMemory(v);
                localStorage.setItem(memoryKey, v ? "on" : "off");
              }}
            />
            <h3>{t("Uploaded files", "ملفاتك")}</h3>
            {docs.map((doc) => (
              <div className="bar" key={doc.id}>
                <button
                  disabled={attached.length + files.length >= 10}
                  onClick={() => {
                    if (!attached.some((x) => x.id === doc.id))
                      setAttached([...attached, doc]);
                    setSettings(false);
                  }}
                >
                  {doc.filename}
                </button>
                <button
                  aria-label="Delete file"
                  onClick={() => {
                    if (confirm(t("Delete this file?", "مسح الملف؟")))
                      api("documents/" + doc.id, "DELETE")
                        .then(() => {
                          setAttached((a) => a.filter((f) => f.id !== doc.id));
                          refresh();
                        })
                        .catch(warn);
                  }}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
            <button
              onClick={() =>
                api("auth/logout", "POST")
                  .then(() => {
                    Object.keys(sessionStorage)
                      .filter((k) => k.startsWith(drafts) || k === pendingKey)
                      .forEach((k) => sessionStorage.removeItem(k));
                    signout();
                  })
                  .catch((e) => {
                    if (e instanceof ApiError && e.status === 401) signout();
                    else warn(e);
                  })
              }
            >
              <LogOut />
              {t("Sign out", "تسجيل الخروج")}
            </button>
          </section>
        </div>
      )}
      {preview && (
        <div className="overlay">
          <section
            className="editor panel"
            aria-label={preview.title}
            role="dialog"
            aria-modal="true"
          >
            <div className="bar">
              <strong>{preview.title}</strong>
              <button
                aria-label="Close editor"
                onClick={() => setPreview(undefined)}
              >
                <X />
              </button>
            </div>
            <textarea
              dir="auto"
              value={preview.text}
              onChange={(e) => edit(preview.title, e.target.value)}
            />
            <ExportMenu text={preview.text} ar={ar} />
          </section>
        </div>
      )}
    </main>
  );
}
