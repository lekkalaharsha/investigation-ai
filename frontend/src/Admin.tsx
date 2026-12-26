import { useCallback, useEffect, useState } from "react";
import { ApiError, download, get, post, fetchAndSave } from "./api";
import { Field, useForm } from "./Entry";
import { ACTIONS, type Bilingual, ErrorNote, ROLES, T, time } from "./text";

type Account = { id: string; username: string; role: string; locked_out: boolean; last_login: string | null };
type Entry = { seq: number; ts: string; user_id: string | null; computer_name: string; action: string; hash: string };
type Check = { ok: boolean; rows: number; problem: string | null };

const PAGE = 100;
const codeOf = (e: unknown) => (e instanceof ApiError ? e.code : "internal_error");

export function Admin() {
  const [tab, setTab] = useState<"users" | "audit">("users");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    get<Account[]>("/admin/users").then(setAccounts, (e) => setError(codeOf(e)));
  }, []);
  useEffect(load, [load]);

  const tabs: [typeof tab, Bilingual][] = [
    ["users", ["பயனர்கள்", "Users"]],
    ["audit", ["தணிக்கைப் பதிவு", "Audit log"]],
  ];
  return (
    <>
      <nav>
        {tabs.map(([id, label]) => (
          <button key={id} aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>
            <T t={label} />
          </button>
        ))}
      </nav>
      <main>
        <ErrorNote code={error} />
        {tab === "users" ? <Users accounts={accounts} reload={load} /> : <Audit accounts={accounts} />}
        <Export />
      </main>
    </>
  );
}

function Users({ accounts, reload }: { accounts: Account[]; reload: () => void }) {
  const [added, setAdded] = useState("");
  const [error, setError] = useState("");
  const f = useForm(async (v) => {
    setAdded("");
    await post("/admin/users", { username: v.username, password: v.password, role: v.role });
    setAdded(v.username ?? "");
    reload();
  });
  return (
    <div className="split">
      <section>
        <h1>
          <T t={["பயனர்கள்", "Users"]} />
        </h1>
        <ErrorNote code={error} />
        <table>
          <thead>
            <tr>
              <th><T t={["பயனர் பெயர்", "Username"]} /></th>
              <th><T t={["பொறுப்பு", "Role"]} /></th>
              <th><T t={["கடைசி உள்நுழைவு", "Last login"]} /></th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((a) => (
              <tr key={a.id}>
                <td>
                  {a.username}
                  {a.locked_out && (
                    <button
                      className="quiet"
                      onClick={() => post(`/admin/users/${a.id}/reset-lockout`).then(reload, (e) => setError(codeOf(e)))}
                    >
                      <T t={["கணக்குப் பூட்டை நீக்கு", "Unlock account"]} />
                    </button>
                  )}
                </td>
                <td><T t={ROLES[a.role]!} /></td>
                <td>{a.last_login ? time.format(new Date(a.last_login)) : <T t={["இன்னும் இல்லை", "Not yet"]} />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="side">
        <h2>
          <T t={["பயனரைச் சேர்", "Add a user"]} />
        </h2>
        <form onSubmit={f.onSubmit}>
          <Field label={["பயனர் பெயர்", "Username"]} name="username" />
          <Field label={["கடவுச்சொல்", "Password"]} name="password" type="password" autoComplete="new-password" />
          <label className="field">
            <T t={["பொறுப்பு", "Role"]} />
            <select name="role" defaultValue="io">
              {Object.entries(ROLES).map(([id, [ta, en]]) => (
                <option key={id} value={id}>{`${ta} / ${en}`}</option>
              ))}
            </select>
          </label>
          <ErrorNote code={f.error} />
          {added && (
            <p className="note good" role="status">
              <T t={[`${added} சேர்க்கப்பட்டார்.`, `Added ${added}.`]} />
            </p>
          )}
          <button disabled={f.busy}>
            <T t={["பயனரைச் சேர்", "Add user"]} />
          </button>
        </form>
      </section>
    </div>
  );
}

const PROBLEMS: Record<string, Bilingual> = {
  entry_changed_or_removed: ["ஒரு பதிவு மாற்றப்பட்டுள்ளது அல்லது நீக்கப்பட்டுள்ளது.", "An entry was changed or removed."],
  newest_entries_removed: ["சமீபத்திய பதிவுகள் நீக்கப்பட்டுள்ளன.", "The newest entries were removed."],
  head_record_missing: [
    "கடைசிப் பதிவைக் குறிக்கும் கோப்பு ஒருமுறை காணாமல் போனது. அப்போது பதிவுகள் நீக்கப்பட்டனவா என்று உறுதியாகச் சொல்ல முடியாது.",
    "The file that records the newest entry went missing at some point, so entries removed at that time cannot be ruled out. The entries shown fit together.",
  ],
  head_record_damaged: [
    "கடைசிப் பதிவைக் குறிக்கும் கோப்பு ஒருமுறை சேதமடைந்தது (எ.கா. மின்தடை). அப்போது பதிவுகள் நீக்கப்பட்டனவா என்று உறுதியாகச் சொல்ல முடியாது.",
    "The file that records the newest entry was damaged at some point, for example by a power cut, so entries removed at that time cannot be ruled out. The entries shown fit together.",
  ],
};

function Export() {
  const [error, setError] = useState("");
  return (
    <div className="export">
      <p>
        <T
          t={[
            "பதிவுகளை அடையாளங்கள் மறைக்கப்பட்ட நிலையில் மட்டுமே ஏற்றுமதி செய்யலாம்.",
            "Records can leave this computer only with every identifier replaced.",
          ]}
        />
      </p>
      <ErrorNote code={error} />
      <button
        className="quiet"
        onClick={() => {
          setError("");
          fetchAndSave("/admin/anonymised-export", "anonymised.zip").catch(() => setError("internal_error"));
        }}
      >
        <T t={["அடையாளம் மறைத்து ஏற்றுமதி செய்", "Export anonymised records"]} />
      </button>
    </div>
  );
}

function Audit({ accounts }: { accounts: Account[] }) {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [more, setMore] = useState(false);
  const [check, setCheck] = useState<Check | null>(null);
  const [error, setError] = useState("");
  const failed = (e: unknown) => setError(codeOf(e));

  const load = useCallback((before?: number) => {
    get<Entry[]>(`/admin/audit?limit=${PAGE}${before ? `&before=${before}` : ""}`).then((page) => {
      setEntries((old) => (before ? [...old, ...page] : page));
      setMore(page.length === PAGE);
    }, failed);
  }, []);
  useEffect(() => load(), [load]);

  const name = (id: string | null) => accounts.find((a) => a.id === id)?.username ?? "";
  return (
    <section>
      <div className="row spread">
        <h1>
          <T t={["தணிக்கைப் பதிவு", "Audit log"]} />
        </h1>
        <div className="row">
          <button className="quiet" onClick={() => get<Check>("/admin/audit/verify").then(setCheck, failed)}>
            <T t={["பதிவைச் சரிபார்", "Check the log"]} />
          </button>
          <button onClick={() => download("/admin/audit/export", "audit_log.csv").then(() => load(), failed)}>
            <T t={["CSV ஆக ஏற்றுமதி செய்", "Export as CSV"]} />
          </button>
        </div>
      </div>
      <ErrorNote code={error} />
      {check?.ok && (
        <p className="note good" role="status">
          <T t={[`${check.rows} பதிவுகளும் மாற்றப்படவில்லை.`, `All ${check.rows} entries are intact.`]} />
        </p>
      )}
      {check && !check.ok && (
        <p className="note bad" role="alert">
          <T t={PROBLEMS[check.problem ?? ""] ?? PROBLEMS.entry_changed_or_removed!} />
        </p>
      )}
      <ol className={check && !check.ok ? "chain broken" : "chain"}>
        {entries.map((e) => (
          <li key={e.seq}>
            <T t={ACTIONS[e.action] ?? [e.action, e.action]} />
            <span>{name(e.user_id)}</span>
            <span>{e.computer_name}</span>
            <time dateTime={e.ts}>{time.format(new Date(e.ts))}</time>
          </li>
        ))}
      </ol>
      {more && (
        <button className="quiet" onClick={() => load(entries.at(-1)?.seq)}>
          <T t={["பழைய பதிவுகளைக் காட்டு", "Show older entries"]} />
        </button>
      )}
    </section>
  );
}
