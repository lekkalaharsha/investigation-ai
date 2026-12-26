import { useCallback, useEffect, useState } from "react";
import { Admin } from "./Admin";
import { get, onSessionChange, post, setSession } from "./api";
import { Lock, Login, Setup } from "./Entry";
import { ROLES, T, ErrorNote } from "./text";

export type User = { username: string; role: string };
type Stage = "starting" | "failed" | "setup" | "login" | "inside";

const CHECK_LOCK_MS = 10_000;
const REPORT_ACTIVITY_MS = 15_000;

export function App() {
  const [stage, setStage] = useState<Stage>("starting");
  const [user, setUser] = useState<User | null>(null);
  const [locked, setLocked] = useState(false);

  const leave = useCallback(() => {
    setSession("");
    setUser(null);
    setLocked(false);
    setStage("login");
  }, []);

  useEffect(() => {
    onSessionChange(() => setLocked(true), leave);
    get<{ needed: boolean }>("/setup").then(
      (s) => setStage(s.needed ? "setup" : "login"),
      () => setStage("failed"),
    );
  }, [leave]);

  // The backend decides when the screen locks; this only reports activity and asks.
  useEffect(() => {
    if (stage !== "inside" || locked) return;
    let last = 0;
    const active = () => {
      if (Date.now() - last < REPORT_ACTIVITY_MS) return;
      last = Date.now();
      post("/auth/activity").catch(() => {});
    };
    const timer = setInterval(() => {
      get<{ locked: boolean }>("/auth/session").then(
        (s) => s.locked && setLocked(true),
        () => {},
      );
    }, CHECK_LOCK_MS);
    const events = ["pointerdown", "pointermove", "keydown", "wheel"] as const;
    events.forEach((e) => window.addEventListener(e, active, { passive: true }));
    return () => {
      clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, active));
    };
  }, [stage, locked]);

  if (stage === "starting") return null;
  if (stage === "failed") return <ErrorNote code="app_not_answering" />;
  if (stage === "setup") return <Setup done={() => setStage("login")} />;
  if (stage === "login" || !user)
    return (
      <Login
        done={(u) => {
          setUser(u);
          setLocked(false);
          setStage("inside");
        }}
      />
    );

  const logout = () => post("/auth/logout").then(leave, leave);
  return (
    <>
      {locked && <Lock user={user} done={() => setLocked(false)} logout={logout} />}
      <div className="shell" hidden={locked}>
        <header>
          <strong className="brand">InvestigationAI</strong>
          <span className="who">
            {user.username}
            <T t={ROLES[user.role]!} />
          </span>
          <button className="quiet" onClick={() => post("/auth/lock").then(() => setLocked(true), () => {})}>
            <T t={["திரையைப் பூட்டு", "Lock screen"]} />
          </button>
          <button className="quiet" onClick={logout}>
            <T t={["வெளியேறு", "Log out"]} />
          </button>
        </header>
        {user.role === "admin" ? <Admin /> : <OfficerHome />}
      </div>
    </>
  );
}

function OfficerHome() {
  return (
    <main>
      <h1>
        <T t={["வழக்குகள்", "Cases"]} />
      </h1>
      <p className="empty">
        <T
          t={[
            "இன்னும் வழக்குகள் இல்லை. வழக்கு உருவாக்கும் வசதி அடுத்த பதிப்பில் வரும்.",
            "There are no cases yet. Creating a case comes in the next version.",
          ]}
        />
      </p>
    </main>
  );
}
