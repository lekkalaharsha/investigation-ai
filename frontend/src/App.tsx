import { useCallback, useEffect, useState } from "react";
import { Admin } from "./Admin";
import { get, onSessionChange, post, setSession } from "./api";
import { Lock, Login, Setup } from "./Entry";
import { ROLES, T, ErrorNote } from "./text";

export type User = { username: string; role: string };
type Stage = "starting" | "failed" | "setup" | "login" | "inside";

const CHECK_LOCK_MS = 10_000;
const REPORT_ACTIVITY_MS = 15_000;
const FAILED_CHECKS_BEFORE_LOCK = 3;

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

  // The backend decides when the session locks. The page also hides itself when it has seen no activity for
  // that long, or when the backend stops answering: an error must never leave case data on the screen.
  useEffect(() => {
    if (stage !== "inside" || locked) return;
    let reported = 0;
    let lastInput = Date.now();
    let idleMs = Infinity;
    let failures = 0;
    const active = () => {
      lastInput = Date.now();
      if (lastInput - reported < REPORT_ACTIVITY_MS) return;
      reported = lastInput;
      post("/auth/activity").catch(() => {});
    };
    const lockNow = () => {
      setLocked(true);
      post("/auth/lock").catch(() => {});
    };
    const check = () => {
      if (Date.now() - lastInput >= idleMs) return lockNow();
      get<{ locked: boolean; idle_minutes: number }>("/auth/session").then(
        (s) => {
          failures = 0;
          idleMs = s.idle_minutes * 60_000;
          if (s.locked) setLocked(true);
        },
        () => {
          failures += 1;
          if (failures >= FAILED_CHECKS_BEFORE_LOCK) lockNow();
        },
      );
    };
    check();
    const timer = setInterval(check, CHECK_LOCK_MS);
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

  const lock = () => {
    setLocked(true);
    post("/auth/lock").catch(() => {});
  };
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
          <button className="quiet" onClick={lock}>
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
