import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get, post } from "./api";
import { type Bilingual, ErrorNote, T, TOOL_FIELDS, TOOL_NAMES } from "./text";

type Source = { case: string; file: string; row: number; page: number | null };
type Message = {
  role: "officer" | "assistant";
  body: string;
  meta: { document?: { kind: string; addressee: string }; params?: Record<string, unknown>; tool?: string; refused?: boolean; written_by?: string; sources?: Source[]; source_total?: number };
};
type Info = { model: "absent" | "loading" | "ready" | "failed"; tools: { name: string; fields: string[] }[] };

const MODEL: Record<Info["model"], Bilingual> = {
  ready: ["கேள்வியைத் தமிழிலோ ஆங்கிலத்திலோ தட்டச்சு செய்யலாம்.", "Type a question in Tamil or English."],
  loading: ["மாதிரி ஏற்றப்படுகிறது. அதுவரை கீழே ஒரு பகுப்பாய்வைத் தேர்ந்தெடுக்கவும்.", "The model is loading. Until then, choose an analysis below."],
  absent: ["மொழி மாதிரி நிறுவப்படவில்லை. கீழே ஒரு பகுப்பாய்வைத் தேர்ந்தெடுக்கவும்.", "No language model is installed. Choose an analysis below."],
  failed: ["மொழி மாதிரி தொடங்கவில்லை. கீழே ஒரு பகுப்பாய்வைத் தேர்ந்தெடுக்கவும்.", "The language model did not start. Choose an analysis below."],
};

/** The case conversation. Every figure shown comes from the imported records, with its file and row. */
export function Assistant({ caseId }: { caseId: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [info, setInfo] = useState<Info | null>(null);
  const [question, setQuestion] = useState("");
  const [tool, setTool] = useState("");
  const [args, setArgs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);

  const load = useCallback(() => get<Message[]>(`/cases/${caseId}/chat`).then(setMessages, () => {}), [caseId]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    const look = () => get<Info>("/assistant").then(setInfo, () => {});
    look();
    const timer = setInterval(look, 10_000);
    return () => clearInterval(timer);
  }, []);

  const send = (body: object) => {
    setBusy(true);
    setError("");
    post<Message>(`/cases/${caseId}/chat`, body)
      .then(
        async (reply) => {
          if (reply.meta.document) window.dispatchEvent(new CustomEvent("make-document", { detail: reply.meta.document }));
          setQuestion("");
          await load();
          end.current?.scrollIntoView({ block: "nearest" });
        },
        (x) => setError(x instanceof ApiError ? x.code : "internal_error"),
      )
      .finally(() => setBusy(false));
  };
  const ask = (e: FormEvent) => {
    e.preventDefault();
    if (question.trim()) send({ question });
  };
  const run = (e: FormEvent) => {
    e.preventDefault();
    if (tool) send({ tool, args: Object.fromEntries(Object.entries(args).filter(([, v]) => v !== "")) });
  };
  const fields = info?.tools.find((t) => t.name === tool)?.fields ?? [];

  return (
    <section className="assistant">
      <h2>
        <T t={["உதவியாளர்", "Assistant"]} />
      </h2>
      <ol className="talk">
        {messages.map((m, i) => (
          <li key={i} className={m.role}>
            <p className="said">{TOOL_NAMES[m.body.slice(1, -1)] ? <T t={TOOL_NAMES[m.body.slice(1, -1)]!} /> : m.body}</p>
            {m.role === "assistant" && !!Object.keys(m.meta.params ?? {}).length && (
              <p className="why">
                <T t={["பயன்படுத்தப்பட்ட வடிகட்டிகள்", "Chosen by"]} />
                {Object.entries(m.meta.params ?? {})
                  .filter(([, v]) => v !== null)
                  .map(([k, v]) => `${TOOL_FIELDS[k]?.[1] ?? k.replaceAll("_", " ")}: ${String(v)}`)
                  .join("; ")}
              </p>
            )}
            {!!m.meta.sources?.length && (
              <details>
                <summary>
                  <T t={[`ஆதாரங்கள் (${m.meta.source_total})`, `Sources (${m.meta.source_total})`]} />
                </summary>
                <ul>
                  {m.meta.sources.map((s, n) => (
                    <li key={n}>
                      {s.case}: {s.file}, {s.page ? `page ${s.page}, ` : ""}row {s.row}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {m.role === "assistant" && !m.meta.refused && !m.meta.document && (
              <p className="why">
                <T
                  t={
                    m.meta.written_by === "model"
                      ? ["மாதிரி எழுதியது; எண்கள் தரவுடன் சரிபார்க்கப்பட்டன", "Worded by the model; figures checked against the data"]
                      : ["தரவிலிருந்து நேரடியாகப் பட்டியலிடப்பட்டது", "Listed directly from the data"]
                  }
                />
              </p>
            )}
          </li>
        ))}
      </ol>
      <div ref={end} />
      {info && (
        <p>
          <T t={MODEL[info.model]} />
        </p>
      )}
      <ErrorNote code={error} />
      {info && (
        <form className="ask" onSubmit={ask}>
          <label className="field">
            <T t={["உங்கள் கேள்வி", "Your question"]} />
            <textarea name="question" rows={2} maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} />
          </label>
          <button disabled={busy}>
            <T t={["கேள்", "Ask"]} />
          </button>
        </form>
      )}
      <form className="columns" onSubmit={run}>
        <label className="field">
          <T t={["பகுப்பாய்வு", "Analysis"]} />
          <select
            name="tool"
            value={tool}
            onChange={(e) => {
              setTool(e.target.value);
              setArgs({});
            }}
          >
            <option value="">-</option>
            {info?.tools.map((t) => (
              <option key={t.name} value={t.name}>
                {TOOL_NAMES[t.name]?.[1] ?? t.name} / {TOOL_NAMES[t.name]?.[0] ?? ""}
              </option>
            ))}
          </select>
        </label>
        {fields.map((f) => (
          <label className="field" key={f}>
            <T t={TOOL_FIELDS[f] ?? [f, f]} />
            <input
              name={f}
              type={f.startsWith("date") ? "date" : f === "at" ? "datetime-local" : "text"}
              value={args[f] ?? ""}
              onChange={(e) => setArgs({ ...args, [f]: e.target.value })}
            />
          </label>
        ))}
        <button disabled={busy || !tool}>
          <T t={["இயக்கு", "Run analysis"]} />
        </button>
      </form>
    </section>
  );
}
