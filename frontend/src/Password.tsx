import { type FormEvent, useState } from "react";
import { ApiError, post } from "./api";
import { ErrorNote, T } from "./text";

export function Password() {
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const change = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const values = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setError("");
    setDone(false);
    post("/auth/password", values).then(
      () => {
        form.reset();
        setDone(true);
      },
      (x) => setError(x instanceof ApiError ? x.code : "internal_error"),
    );
  };
  return (
    <details className="password">
      <summary>
        <T t={["என் கடவுச்சொல்லை மாற்று", "Change my password"]} />
      </summary>
      <form className="columns" onSubmit={change}>
        <label className="field">
          <T t={["தற்போதைய கடவுச்சொல்", "Current password"]} />
          <input name="current" type="password" autoComplete="current-password" required />
        </label>
        <label className="field">
          <T t={["புதிய கடவுச்சொல்", "New password"]} />
          <input name="new" type="password" autoComplete="new-password" required />
        </label>
        <ErrorNote code={error} />
        {done && (
          <p className="note good" role="status">
            <T t={["கடவுச்சொல் மாற்றப்பட்டது.", "Password changed."]} />
          </p>
        )}
        <button>
          <T t={["கடவுச்சொல்லை மாற்று", "Change password"]} />
        </button>
      </form>
    </details>
  );
}
