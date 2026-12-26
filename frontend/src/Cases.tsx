import { useCallback, useEffect, useState } from "react";
import { ApiError, get, patch, post } from "./api";
import { Field, useForm } from "./Entry";
import { Assistant } from "./Assistant";
import { Documents } from "./Documents";
import { Imports } from "./Imports";
import { ACTIONS, type Bilingual, ErrorNote, REASONS, RECORD_TYPES, STATUSES, T, day, size, time } from "./text";

type CaseRow = {
  id: string;
  crime_no: string;
  incident_date: string;
  station: string;
  district: string;
  status: "open" | "closed";
  last_activity_at: string;
  files: number;
};
type CaseDetails = CaseRow & {
  description: string;
  evidence_folder: string | null;
  folder_fixed: boolean;
  scan_complete: boolean;
  parse_job: { id: string; status: string; files: number; done: number } | null;
};
export type EvidenceFile = {
  id: string;
  rel_path: string;
  size: number;
  sha256: string | null;
  first_read_at: string;
  record_type: string;
  type_corrected: boolean;
  status: string;
  status_reason: string | null;
  integrity: "ok" | "changed" | "missing" | "unverified";
  same_as: string | null;
};
type HistoryEntry = { ts: string; action: string };

declare global {
  interface Window {
    pywebview?: { api: { pick_folder: () => Promise<string | null> } };
  }
}

const codeOf = (e: unknown) => (e instanceof ApiError ? e.code : "internal_error");
const CASE_STATUS: Record<string, Bilingual> = { open: ["நடப்பில்", "Open"], closed: ["முடிந்தது", "Closed"] };
const DETAILS: [name: string, label: Bilingual, type?: string][] = [
  ["crime_no", ["குற்ற எண்", "Crime number"]],
  ["incident_date", ["சம்பவ தேதி", "Incident date"], "date"],
  ["station", ["காவல் நிலையம்", "Police station"]],
  ["district", ["மாவட்டம்", "District"]],
];

export function Cases() {
  const [open, setOpen] = useState<string | null>(null);
  return open ? <CasePage id={open} back={() => setOpen(null)} /> : <CaseList open={setOpen} />;
}

function CaseList({ open }: { open: (id: string) => void }) {
  const [cases, setCases] = useState<CaseRow[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    get<CaseRow[]>("/cases").then(setCases, (e) => setError(codeOf(e)));
  }, []);
  const f = useForm(async (v) => {
    const created = await post<{ id: string }>("/cases", v);
    open(created.id);
  });
  return (
    <main className="split">
      <section>
        <h1>
          <T t={["வழக்குகள்", "Cases"]} />
        </h1>
        <ErrorNote code={error} />
        {cases?.length === 0 && (
          <p className="empty">
            <T t={["இன்னும் வழக்குகள் இல்லை. முதல் வழக்கை இங்கே உருவாக்கவும்.", "There are no cases yet. Create the first one here."]} />
          </p>
        )}
        {!!cases?.length && (
          <table>
            <thead>
              <tr>
                <th><T t={["குற்ற எண்", "Crime number"]} /></th>
                <th><T t={["நிலையம்", "Station"]} /></th>
                <th><T t={["நிலை", "Status"]} /></th>
                <th><T t={["கடைசிச் செயல்பாடு", "Last activity"]} /></th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.id}>
                  <td>
                    <button className="link" onClick={() => open(c.id)}>
                      {c.crime_no}
                    </button>
                  </td>
                  <td>{c.station}, {c.district}</td>
                  <td><T t={CASE_STATUS[c.status]!} /></td>
                  <td>{time.format(new Date(c.last_activity_at))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="side">
        <h2>
          <T t={["வழக்கை உருவாக்கு", "Create a case"]} />
        </h2>
        <form onSubmit={f.onSubmit}>
          {DETAILS.map(([name, label, type]) => (
            <Field key={name} label={label} name={name} type={type} />
          ))}
          <label className="field">
            <T t={["சுருக்கம்", "Description"]} />
            <textarea name="description" rows={3} />
          </label>
          <ErrorNote code={f.error} />
          <button disabled={f.busy}>
            <T t={["வழக்கை உருவாக்கு", "Create case"]} />
          </button>
        </form>
      </section>
    </main>
  );
}

function CasePage({ id, back }: { id: string; back: () => void }) {
  const [details, setDetails] = useState<CaseDetails | null>(null);
  const [files, setFiles] = useState<EvidenceFile[]>([]);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState("");
  const [changing, setChanging] = useState(false);
  const [editing, setEditing] = useState(false);
  const failed = (e: unknown) => setError(codeOf(e));

  const loadFiles = useCallback(() => get<EvidenceFile[]>(`/cases/${id}/files`).then(setFiles, failed), [id]);
  // A reload after an action must not be written to the audit log as the officer opening the case again.
  const load = useCallback(
    (reload = true) => {
      get<CaseDetails>(`/cases/${id}${reload ? "?reload=true" : ""}`).then(setDetails, failed);
      return loadFiles();
    },
    [id, loadFiles],
  );
  useEffect(() => void load(false), [load]);
  useEffect(() => {
    // The screen may have locked while a long check was running: read the result after unlocking.
    const again = () => {
      setError("");
      void load();
    };
    window.addEventListener("unlocked", again);
    return () => window.removeEventListener("unlocked", again);
  }, [load]);
  // While files are being imported, look again every second and a half.
  const importing = details?.parse_job?.status === "queued" || details?.parse_job?.status === "running";
  useEffect(() => {
    if (!importing) return;
    const timer = setInterval(() => void load(), 1500);
    return () => clearInterval(timer);
  }, [importing, load]);
  useEffect(() => {
    if (!scanning) return;
    const timer = setInterval(loadFiles, 1000);
    return () => clearInterval(timer);
  }, [scanning, loadFiles]);

  const read = (request: () => Promise<unknown>) => {
    setError("");
    setScanning(true);
    request().catch(failed).finally(() => {
      setScanning(false);
      load();
    });
  };
  if (!details) return <main><ErrorNote code={error} /></main>;
  const closed = details.status === "closed";
  return (
    <main className="case">
      <div className="row spread">
        <div>
          <button className="link" onClick={back}>
            <T t={["எல்லா வழக்குகளும்", "All cases"]} />
          </button>
          <h1>{details.crime_no}</h1>
          <p>
            {details.station}, {details.district}, {day.format(new Date(details.incident_date))}
          </p>
          {details.description && <p>{details.description}</p>}
        </div>
        <div className="row">
          {!closed && !editing && (
            <button className="quiet" onClick={() => setEditing(true)}>
              <T t={["விவரங்களைத் திருத்து", "Edit details"]} />
            </button>
          )}
          <button
            className="quiet"
            onClick={() => post(`/cases/${id}/status`, { status: closed ? "open" : "closed" }).then(() => load(), failed)}
          >
            <T t={closed ? ["வழக்கை மீண்டும் திற", "Reopen case"] : ["வழக்கை முடி", "Close case"]} />
          </button>
        </div>
      </div>
      {editing && !closed && (
        <EditCase
          details={details}
          done={() => {
            setEditing(false);
            load();
          }}
        />
      )}
      <ErrorNote code={error} />
      {details.evidence_folder === null || changing ? (
        <ChooseFolder
          busy={scanning || closed}
          choose={(path) => {
            setChanging(false);
            read(() => post(`/cases/${id}/folder`, { path }));
          }}
          cancel={changing ? () => setChanging(false) : undefined}
        />
      ) : (
        <Inventory
          details={details}
          files={files}
          scanning={scanning}
          reload={() => void load()}
          change={details.folder_fixed || closed ? undefined : () => setChanging(true)}
          rescan={() => read(() => post(`/cases/${id}/scan`))}
        />
      )}
      <Imports
        caseId={id}
        stamp={`${details.parse_job?.id}${details.parse_job?.status}${details.parse_job?.done}`}
        changed={() => void load()}
      />
      <Assistant caseId={id} />
      <Documents caseId={id} closed={closed} />
      <History id={id} />
    </main>
  );
}

function EditCase({ details, done }: { details: CaseDetails; done: () => void }) {
  const f = useForm(async (v) => {
    await patch(`/cases/${details.id}`, v);
    done();
  });
  return (
    <form className="edit" onSubmit={f.onSubmit}>
      {DETAILS.map(([name, label, type]) => (
        <Field key={name} label={label} name={name} type={type} value={details[name as "station"]} />
      ))}
      <label className="field">
        <T t={["சுருக்கம்", "Description"]} />
        <textarea name="description" rows={3} defaultValue={details.description} />
      </label>
      <ErrorNote code={f.error} />
      <div className="row">
        <button disabled={f.busy}>
          <T t={["விவரங்களைச் சேமி", "Save details"]} />
        </button>
        <button type="button" className="quiet" onClick={done}>
          <T t={["ரத்து", "Cancel"]} />
        </button>
      </div>
    </form>
  );
}

function ChooseFolder({ busy, choose, cancel }: { busy: boolean; choose: (path: string) => void; cancel?: () => void }) {
  const [path, setPath] = useState("");
  const browse = () => window.pywebview?.api.pick_folder().then((p) => p && setPath(p));
  return (
    <section>
      <h2>
        <T t={["ஆதாரக் கோப்புறையைத் தேர்ந்தெடு", "Choose the evidence folder"]} />
      </h2>
      <p>
        <T
          t={[
            "இந்த வழக்கின் கோப்புகள் உள்ள ஒரே கோப்புறையைத் தேர்ந்தெடுக்கவும். கோப்புகள் படிக்க மட்டுமே திறக்கப்படும்; எதுவும் மாற்றப்படாது.",
            "Pick the one folder that holds this case's files. They are opened for reading only and never changed.",
          ]}
        />
      </p>
      <form
        className="row folder"
        onSubmit={(e) => {
          e.preventDefault();
          choose(path);
        }}
      >
        <label className="field">
          <T t={["கோப்புறை", "Folder"]} />
          <input name="path" value={path} onChange={(e) => setPath(e.target.value)} required spellCheck={false} />
        </label>
        {window.pywebview && (
          <button type="button" className="quiet" onClick={browse}>
            <T t={["உலாவு", "Browse"]} />
          </button>
        )}
        <button disabled={busy}>
          <T t={busy ? ["கோப்புகள் படிக்கப்படுகின்றன", "Reading files"] : ["இந்தக் கோப்புறையைப் பயன்படுத்து", "Use this folder"]} />
        </button>
        {cancel && (
          <button type="button" className="quiet" onClick={cancel}>
            <T t={["ரத்து", "Cancel"]} />
          </button>
        )}
      </form>
    </section>
  );
}

const selectable = (f: EvidenceFile) => f.integrity === "ok" && (f.status === "ready" || f.status === "failed");

function Inventory(p: {
  details: CaseDetails;
  files: EvidenceFile[];
  scanning: boolean;
  reload: () => void;
  rescan: () => void;
  change?: () => void;
}) {
  const [unchecked, setUnchecked] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const base = `/cases/${p.details.id}`;
  const closed = p.details.status === "closed";
  const chosen = p.files.filter((f) => selectable(f) && !f.same_as && !unchecked.has(f.id));
  const toggle = (id: string) =>
    setUnchecked((old) => {
      const next = new Set(old);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const act = (request: Promise<unknown>) => {
    setError("");
    request.catch((e) => setError(codeOf(e))).finally(p.reload);
  };
  const changed = p.files.some((f) => f.integrity !== "ok");
  return (
    <section>
      <div className="row spread">
        <div>
          <h2>
            <T t={["கோப்புகள்", "Files"]} />
          </h2>
          <p className="path">{p.details.evidence_folder}</p>
        </div>
        <div className="row">
          {p.change && (
            <button className="quiet" disabled={p.scanning} onClick={p.change}>
              <T t={["கோப்புறையை மாற்று", "Change folder"]} />
            </button>
          )}
          <button className="quiet" disabled={p.scanning || closed} onClick={p.rescan}>
            <T t={p.scanning ? ["கோப்புகள் படிக்கப்படுகின்றன", "Reading files"] : ["கோப்புறையை மீண்டும் சரிபார்", "Check folder again"]} />
          </button>
        </div>
      </div>
      <ErrorNote code={error} />
      {!p.details.scan_complete && !p.scanning && (
        <p className="note bad" role="alert">
          <T
            t={[
              "கோப்புறைச் சரிபார்ப்பு முடியவில்லை. பட்டியல் முழுமையற்றது; மீண்டும் சரிபார்க்கவும்.",
              "The folder check did not finish. This list may be incomplete: check the folder again.",
            ]}
          />
        </p>
      )}
      {changed && (
        <p className="note bad" role="alert">
          <T
            t={[
              "முதலில் படித்த பிறகு சில கோப்புகள் மாறியுள்ளன, காணவில்லை அல்லது சரிபார்க்க முடியவில்லை. முதல் பதிவு அப்படியே வைக்கப்பட்டுள்ளது.",
              "Some files changed, disappeared or could not be checked since they were first read. The first record of each is kept.",
            ]}
          />
        </p>
      )}
      <table className="files">
        <thead>
          <tr>
            <th aria-label="Import" />
            <th><T t={["கோப்பு", "File"]} /></th>
            <th><T t={["பதிவு வகை", "Record type"]} /></th>
            <th><T t={["அளவு", "Size"]} /></th>
            <th><T t={["நிலை", "Status"]} /></th>
          </tr>
        </thead>
        <tbody>
          {p.files.map((f) => (
            <tr key={f.id} className={f.integrity}>
              <td>
                <input
                  type="checkbox"
                  aria-label={`Import ${f.rel_path}`}
                  disabled={!selectable(f) || !!f.same_as || closed}
                  checked={chosen.includes(f)}
                  onChange={() => toggle(f.id)}
                />
              </td>
              <td>
                <details>
                  <summary>{f.rel_path}</summary>
                  <dl>
                    <dt>SHA-256</dt>
                    <dd className="hash">{f.sha256 ?? "-"}</dd>
                    <dt><T t={["முதலில் படித்தது", "First read"]} /></dt>
                    <dd>{time.format(new Date(f.first_read_at))}</dd>
                  </dl>
                </details>
              </td>
              <td>
                {selectable(f) && !closed ? (
                  <select
                    aria-label={`Record type of ${f.rel_path}`}
                    value={f.record_type}
                    onChange={(e) => act(patch(`${base}/files/${f.id}`, { record_type: e.target.value }))}
                  >
                    {Object.entries(RECORD_TYPES)
                      .filter(([key]) => key !== "unknown" || f.record_type === "unknown")
                      .map(([key, [ta, en]]) => (
                        <option key={key} value={key}>{`${en} / ${ta}`}</option>
                      ))}
                  </select>
                ) : (
                  <T t={RECORD_TYPES[f.record_type]!} />
                )}
              </td>
              <td className="number">{size(f.size)}</td>
              <td>
                <T t={f.integrity === "ok" ? STATUSES[f.status]! : STATUSES[f.integrity]!} />
                {f.status_reason && REASONS[f.status_reason] && (
                  <p className="why"><T t={REASONS[f.status_reason]!} /></p>
                )}
                {f.same_as && (
                  <p className="why"><T t={[`${f.same_as} கோப்பின் அதே உள்ளடக்கம்`, `Same content as ${f.same_as}`]} /></p>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!closed && (
        <button
          disabled={!chosen.length || p.scanning}
          onClick={() => act(post(`${base}/parse`, { file_ids: chosen.map((f) => f.id) }))}
        >
          <T
            t={[
              `தேர்ந்தெடுத்த ${chosen.length} கோப்புகளை இறக்குமதி செய்`,
              chosen.length === 1 ? "Import 1 selected file" : `Import ${chosen.length} selected files`,
            ]}
          />
        </button>
      )}
    </section>
  );
}

function History({ id }: { id: string }) {
  const [entries, setEntries] = useState<HistoryEntry[] | null>(null);
  return (
    <details
      className="history"
      onToggle={(e) => {
        if (e.currentTarget.open) get<HistoryEntry[]>(`/cases/${id}/history`).then(setEntries, () => {});
      }}
    >
      <summary>
        <T t={["வழக்கின் செயல்பாட்டு வரலாறு", "Case history"]} />
      </summary>
      <ol>
        {entries?.map((e, i) => (
          <li key={i}>
            <time dateTime={e.ts}>{time.format(new Date(e.ts))}</time>
            <T t={ACTIONS[e.action] ?? [e.action, e.action]} />
          </li>
        ))}
      </ol>
    </details>
  );
}
