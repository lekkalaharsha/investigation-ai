import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, download, get, post } from "./api";
import { type Bilingual, ErrorNote, T, TEMPLATE_FIELDS, time } from "./text";

type Template = { id: string; name: string; kind: Kind; fields: string[] };
type Made = { id: string; name: string; version: number; format: string; author: string; created_at: string };
type Kind = "report" | "letter" | "email";

const KINDS: Record<Kind, Bilingual> = {
  report: ["அறிக்கை", "Report"],
  letter: ["அதிகாரப்பூர்வ கடிதம்", "Official letter"],
  email: ["மின்னஞ்சல் வரைவு", "Email draft"],
};

const base64 = (file: File) =>
  new Promise<string>((done, failed) => {
    const reader = new FileReader();
    reader.onload = () => done(String(reader.result).split(",")[1] ?? "");
    reader.onerror = failed;
    reader.readAsDataURL(file);
  });

/** Reports, letters and email drafts. The app never sends anything. */
export function Documents({ caseId, closed }: { caseId: string; closed: boolean }) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [made, setMade] = useState<Made[]>([]);
  const [kind, setKind] = useState<Kind>("report");
  const [template, setTemplate] = useState("");
  const [missing, setMissing] = useState<string[]>([]);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const failed = (x: unknown) => setError(x instanceof ApiError ? x.code : "internal_error");

  const load = useCallback(() => {
    get<Made[]>(`/cases/${caseId}/documents`).then(setMade, () => {});
    get<Template[]>("/templates").then(setTemplates, () => {});
  }, [caseId]);
  useEffect(load, [load]);
  useEffect(() => {
    // Asked for in the chat: fill in what was said and let the officer confirm.
    const asked = (e: Event) => {
      const { kind, addressee } = (e as CustomEvent<{ kind: Kind; addressee: string }>).detail;
      setKind(kind);
      setTemplate("");
      setMissing([]);
      setFields((f) => (addressee ? { ...f, addressee } : f));
      document.getElementById("documents")?.scrollIntoView({ block: "start" });
    };
    window.addEventListener("make-document", asked);
    return () => window.removeEventListener("make-document", asked);
  }, []);

  const generate = (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    post<{ missing: string[] }>(`/cases/${caseId}/documents`, { kind, template_id: template || null, fields })
      .then((r) => {
        setMissing(r.missing);
        if (!r.missing.length) load();
      }, failed)
      .finally(() => setBusy(false));
  };
  const upload = async (file: File) => {
    setError("");
    try {
      const name = file.name.replace(/\.[^.]+$/, "");
      const saved = await post<{ id: string }>("/templates", { name, kind, content_base64: await base64(file) });
      load();
      setTemplate(saved.id);
    } catch (x) {
      failed(x);
    }
  };

  return (
    <section id="documents">
      <h2>
        <T t={["ஆவணங்கள்", "Documents"]} />
      </h2>
      <ErrorNote code={error} />
      {!closed && (
        <form className="columns" onSubmit={generate}>
          <label className="field">
            <T t={["ஆவண வகை", "Kind of document"]} />
            <select
              name="kind"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as Kind);
                setTemplate("");
                setMissing([]);
              }}
            >
              {(Object.keys(KINDS) as Kind[]).map((k) => (
                <option key={k} value={k}>
                  {KINDS[k][1]} / {KINDS[k][0]}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <T t={["வார்ப்புரு", "Template"]} />
            <select name="template" value={template} onChange={(e) => setTemplate(e.target.value)}>
              <option value="">Standard / வழக்கமானது</option>
              {templates
                .filter((t) => t.kind === kind)
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
            </select>
          </label>
          <label className="field">
            <T t={["சொந்த வார்ப்புரு (.docx / .txt)", "Your own template (.docx or .txt)"]} />
            <input type="file" accept=".docx,.txt" onChange={(e) => e.target.files?.[0] && void upload(e.target.files[0])} />
          </label>
          {!!missing.length && (
            <p role="alert">
              <T t={["இந்த விவரங்களை நிரப்பவும்; அதுவரை ஆவணம் உருவாகாது.", "Fill in these details. Nothing is written until they are complete."]} />
            </p>
          )}
          {missing.map((name) => (
            <label className="field" key={name}>
              <T t={TEMPLATE_FIELDS[name] ?? [name, name.replaceAll("_", " ")]} />
              <input name={name} value={fields[name] ?? ""} onChange={(e) => setFields({ ...fields, [name]: e.target.value })} />
            </label>
          ))}
          <button disabled={busy}>
            <T t={["ஆவணத்தை உருவாக்கு", "Create document"]} />
          </button>
        </form>
      )}
      {!!made.length && (
        <table className="files">
          <thead>
            <tr>
              <th><T t={["ஆவணம்", "Document"]} /></th>
              <th><T t={["உருவாக்கியவர்", "Created by"]} /></th>
              <th><T t={["நேரம்", "Time"]} /></th>
            </tr>
          </thead>
          <tbody>
            {made.map((d) => (
              <tr key={d.id}>
                <td>
                  <button
                    className="link"
                    onClick={() => download(`/cases/${caseId}/documents/${d.id}`, `${d.name}_v${d.version}.${d.format}`).catch(failed)}
                  >
                    {d.name}_v{d.version}.{d.format}
                  </button>
                </td>
                <td>{d.author}</td>
                <td>{time.format(new Date(d.created_at))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
