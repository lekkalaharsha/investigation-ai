import { type FormEvent, type ReactNode, useState } from "react";
import type { User } from "./App";
import { ApiError, post, setSession } from "./api";
import { type Bilingual, ErrorNote, T } from "./text";

function Cover({ title, lead, children }: { title: Bilingual; lead?: Bilingual; children: ReactNode }) {
  return (
    <div className="cover">
      <aside>
        <strong className="brand">InvestigationAI</strong>
        <p>
          <T t={["இந்தக் கணினியில் மட்டும் இயங்குகிறது. இணையம் தேவையில்லை.", "Runs only on this computer. No internet needed."]} />
        </p>
      </aside>
      <main>
        <h1>
          <T t={title} />
        </h1>
        {lead && (
          <p className="lead">
            <T t={lead} />
          </p>
        )}
        {children}
      </main>
    </div>
  );
}

export function Field(p: { label: Bilingual; name: string; type?: string; autoFocus?: boolean; autoComplete?: string; value?: string }) {
  return (
    <label className="field">
      <T t={p.label} />
      <input
        name={p.name}
        type={p.type ?? "text"}
        defaultValue={p.value}
        required
        autoFocus={p.autoFocus}
        autoComplete={p.autoComplete ?? "off"}
        spellCheck={false}
      />
    </label>
  );
}

export function useForm(submit: (values: Record<string, string>) => Promise<void>) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setError("");
    try {
      await submit(Object.fromEntries(new FormData(form)) as Record<string, string>);
      form.reset();
    } catch (x) {
      setError(x instanceof ApiError ? x.code : "internal_error");
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, onSubmit };
}

const USERNAME: Bilingual = ["பயனர் பெயர்", "Username"];
const PASSWORD: Bilingual = ["கடவுச்சொல்", "Password"];

export function Setup({ done }: { done: () => void }) {
  const f = useForm(async (v) => {
    if (v.password !== v.again) throw new ApiError(0, "passwords_differ");
    await post("/setup/admin", { username: v.username, password: v.password });
    done();
  });
  return (
    <Cover
      title={["முதல் நிர்வாகியை உருவாக்கு", "Create the first admin"]}
      lead={[
        "நிர்வாகி பயனர்களையும் தணிக்கைப் பதிவையும் நிர்வகிப்பார். வழக்குத் தரவை அவரால் பார்க்க முடியாது.",
        "The admin manages users and the audit log, and cannot open case data.",
      ]}
    >
      <form onSubmit={f.onSubmit}>
        <Field label={USERNAME} name="username" autoFocus />
        <Field label={["கடவுச்சொல் (குறைந்தது 10 எழுத்துகள்)", "Password (at least 10 characters)"]} name="password" type="password" autoComplete="new-password" />
        <Field label={["கடவுச்சொல்லை மீண்டும் உள்ளிடவும்", "Type the password again"]} name="again" type="password" autoComplete="new-password" />
        <ErrorNote code={f.error} />
        <button disabled={f.busy}>
          <T t={["நிர்வாகியை உருவாக்கு", "Create admin"]} />
        </button>
      </form>
    </Cover>
  );
}

export function Login({ done }: { done: (u: User) => void }) {
  const f = useForm(async (v) => {
    const r = await post<User & { session: string }>("/auth/login", { username: v.username, password: v.password });
    setSession(r.session);
    done({ username: r.username, role: r.role });
  });
  return (
    <Cover title={["உள்நுழை", "Log in"]}>
      <form onSubmit={f.onSubmit}>
        <Field label={USERNAME} name="username" autoFocus />
        <Field label={PASSWORD} name="password" type="password" />
        <ErrorNote code={f.error} />
        <button disabled={f.busy}>
          <T t={["உள்நுழை", "Log in"]} />
        </button>
      </form>
    </Cover>
  );
}

export function Lock({ user, done, logout }: { user: User; done: () => void; logout: () => void }) {
  const f = useForm(async (v) => {
    await post("/auth/unlock", { password: v.password });
    done();
  });
  return (
    <Cover
      title={["திரை பூட்டப்பட்டுள்ளது", "Screen locked"]}
      lead={[`தொடர ${user.username} கடவுச்சொல்லை உள்ளிடவும்.`, `Enter the password for ${user.username} to continue.`]}
    >
      <form onSubmit={f.onSubmit}>
        <Field label={PASSWORD} name="password" type="password" autoFocus />
        <ErrorNote code={f.error} />
        <div className="row">
          <button disabled={f.busy}>
            <T t={["திற", "Unlock"]} />
          </button>
          <button type="button" className="quiet" onClick={logout}>
            <T t={["வெளியேறு", "Log out"]} />
          </button>
        </div>
      </form>
    </Cover>
  );
}
