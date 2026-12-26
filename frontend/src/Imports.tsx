import { useEffect, useState } from "react";
import { ApiError, get, post } from "./api";
import { COLUMNS, ErrorNote, REASONS, ROW_PROBLEMS, T, WARNINGS } from "./text";

type Summary = {
  file_id: string;
  rel_path: string;
  status: "queued" | "parsed" | "failed";
  reason: string | null;
  rows_read: number | null;
  rows_ok: number | null;
  rows_rejected: number | null;
  warnings: Record<string, number> | null;
  header: string[] | null;
  sample: string[][] | null;
  fields: string[];
};
type Rejected = { row_no: number; page_no: number | null; reason: string; raw: string };

const count = new Intl.NumberFormat("en-IN");

/** What was read from each confirmed file, and what was not. */
export function Imports({ caseId, stamp, changed }: { caseId: string; stamp: string; changed: () => void }) {
  const [rows, setRows] = useState<Summary[]>([]);
  useEffect(() => {
    get<Summary[]>(`/cases/${caseId}/imports`).then(setRows, () => {});
  }, [caseId, stamp]);
  if (!rows.length) return null;
  return (
    <section>
      <h2>
        <T t={["இறக்குமதிச் சுருக்கம்", "Import summary"]} />
      </h2>
      <table className="files">
        <thead>
          <tr>
            <th><T t={["கோப்பு", "File"]} /></th>
            <th className="number"><T t={["படித்த வரிசைகள்", "Rows read"]} /></th>
            <th className="number"><T t={["சேர்த்தவை", "Imported"]} /></th>
            <th><T t={["கவனிக்க வேண்டியவை", "To check"]} /></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.file_id}>
              <td>{r.rel_path}</td>
              <td className="number">{r.status === "parsed" ? count.format(r.rows_read ?? 0) : "-"}</td>
              <td className="number">{r.status === "parsed" ? count.format(r.rows_ok ?? 0) : "-"}</td>
              <td>
                {r.status === "queued" && <T t={["காத்திருக்கிறது", "Waiting"]} />}
                {r.status === "failed" && (
                  <p className="bad-text"><T t={REASONS[r.reason ?? ""] ?? REASONS.import_failed!} /></p>
                )}
                {!!r.rows_rejected && <RejectedRows caseId={caseId} file={r} />}
                {Object.entries(r.warnings ?? {}).map(([name, n]) => (
                  <p className="why" key={name}>
                    <T t={WARNINGS[name]?.(n) ?? [name, name]} />
                  </p>
                ))}
                {r.status === "failed" && r.reason === "unknown_layout" && !!r.header && (
                  <Columns caseId={caseId} file={r} done={changed} />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function RejectedRows({ caseId, file }: { caseId: string; file: Summary }) {
  const [rows, setRows] = useState<Rejected[] | null>(null);
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open) get<Rejected[]>(`/cases/${caseId}/files/${file.file_id}/rejected`).then(setRows, () => {});
      }}
    >
      <summary>
        <T
          t={[
            `${count.format(file.rows_rejected!)} வரிசைகள் சேர்க்கப்படவில்லை`,
            file.rows_rejected === 1 ? "1 row was not imported" : `${count.format(file.rows_rejected!)} rows were not imported`,
          ]}
        />
      </summary>
      <ul className="rejected">
        {rows?.map((r) => (
          <li key={`${r.row_no}`}>
            <strong>{r.page_no ? `Page ${r.page_no}, row ${r.row_no}` : `Row ${r.row_no}`}</strong>
            <T t={ROW_PROBLEMS[r.reason] ?? [r.reason, r.reason]} />
            <code>{r.raw}</code>
          </li>
        ))}
      </ul>
    </details>
  );
}

function Columns({ caseId, file, done }: { caseId: string; file: Summary; done: () => void }) {
  const [mapping, setMapping] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const header = file.header!;
  return (
    <form
      className="columns"
      onSubmit={(e) => {
        e.preventDefault();
        setError("");
        post(`/cases/${caseId}/files/${file.file_id}/mapping`, { mapping }).then(done, (x) =>
          setError(x instanceof ApiError ? x.code : "internal_error"),
        );
      }}
    >
      <p>
        <T
          t={[
            "ஒவ்வொரு விவரமும் எந்த நெடுவரிசையில் உள்ளது என்று தேர்ந்தெடுக்கவும். இல்லாதவற்றை விட்டுவிடவும்.",
            "Choose the column that holds each item. Leave out what the file does not have.",
          ]}
        />
      </p>
      {file.fields.map((field) => (
        <label className="field" key={field}>
          <T t={COLUMNS[field] ?? [field, field]} />
          <select
            aria-label={COLUMNS[field]?.[1] ?? field}
            value={mapping[field] ?? ""}
            onChange={(e) => {
              const next = { ...mapping };
              if (e.target.value === "") delete next[field];
              else next[field] = Number(e.target.value);
              setMapping(next);
            }}
          >
            <option value="">-</option>
            {header.map((name, i) => (
              <option key={i} value={i}>
                {name}
                {file.sample?.[0]?.[i] ? ` (${file.sample[0][i]})` : ""}
              </option>
            ))}
          </select>
        </label>
      ))}
      <ErrorNote code={error} />
      <button>
        <T t={["இந்த நெடுவரிசைகளைப் பயன்படுத்து", "Use these columns"]} />
      </button>
    </form>
  );
}
