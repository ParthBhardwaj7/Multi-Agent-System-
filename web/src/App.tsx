import { useEffect, useState, type FormEvent } from "react";
import { clearToken, getToken, login, setToken, type TokenResponse } from "./api";
import { DatabasePage } from "./pages/Database";
import { EvaluationsPage } from "./pages/Evaluations";
import { MemoryPage } from "./pages/Memory";
import { OverviewPage } from "./pages/Overview";
import { PerformancePage } from "./pages/Performance";
import { PlaygroundPage } from "./pages/Playground";
import { RunsPage } from "./pages/Runs";
import { SecurityPage } from "./pages/Security";
import { SettingsPage } from "./pages/Settings";

export type PageId =
  | "overview"
  | "playground"
  | "runs"
  | "memory"
  | "database"
  | "security"
  | "performance"
  | "evaluations"
  | "settings";

const NAV: Array<{ id: PageId; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "playground", label: "Playground" },
  { id: "runs", label: "Agent Runs" },
  { id: "memory", label: "Memory" },
  { id: "database", label: "Database" },
  { id: "security", label: "Security Lab" },
  { id: "performance", label: "Performance" },
  { id: "evaluations", label: "Evaluations" },
  { id: "settings", label: "Settings" },
];

export function App() {
  const [page, setPage] = useState<PageId>("playground");
  const [session, setSession] = useState<TokenResponse | null>(null);
  const [authed, setAuthed] = useState(Boolean(getToken()));
  const [theme, setTheme] = useState(document.documentElement.dataset.theme === "light" ? "light" : "dark");

  useEffect(() => {
    const onLost = () => {
      setAuthed(false);
      setSession(null);
    };
    window.addEventListener("mao-unauthorized", onLost);
    return () => window.removeEventListener("mao-unauthorized", onLost);
  }, []);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    localStorage.setItem("mao.theme", next);
  }

  if (!authed) {
    return (
      <Login
        onSuccess={(token) => {
          setSession(token);
          setAuthed(true);
          setPage("playground");
        }}
      />
    );
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="mark">M</div>
          <div>
            <h1>Control Center</h1>
            <p>Orchestrator</p>
          </div>
        </div>
        <nav className="nav" aria-label="Primary">
          {NAV.map((item) => (
            <button
              key={item.id}
              className={page === item.id ? "active" : ""}
              onClick={() => setPage(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="side-foot">
          <div className="who">
            Signed in as <strong>{session?.role ?? "session"}</strong>
            {session?.user_id ? <div className="mono">{session.user_id.slice(0, 8)}</div> : null}
          </div>
          <div className="row">
            <button className="btn-ghost" onClick={toggleTheme}>
              {theme === "dark" ? "Light" : "Dark"}
            </button>
            <button
              className="btn-ghost"
              onClick={() => {
                clearToken();
                setAuthed(false);
                setSession(null);
              }}
            >
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <main className="main" data-testid={`page-${page}`}>
        {page === "overview" && <OverviewPage />}
        {page === "playground" && <PlaygroundPage />}
        {page === "runs" && <RunsPage />}
        {page === "memory" && <MemoryPage />}
        {page === "database" && <DatabasePage />}
        {page === "security" && <SecurityPage />}
        {page === "performance" && <PerformancePage />}
        {page === "evaluations" && <EvaluationsPage />}
        {page === "settings" && <SettingsPage />}
      </main>
    </div>
  );
}

function Login({ onSuccess }: { onSuccess: (token: TokenResponse) => void }) {
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const token = await login(apiKey.trim());
      setToken(token.access_token);
      onSuccess(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="card login-card" data-testid="login-form" onSubmit={submit}>
        <div className="pill">Local orchestrator</div>
        <h2>Sign in to the control center</h2>
        <p className="muted">
          Exchange your API key for a short-lived session. The key is sent once and is not kept in the browser.
        </p>
        {error ? <div className="banner" data-testid="login-error">{error}</div> : null}
        <label htmlFor="api-key">API key</label>
        <input
          id="api-key"
          type="password"
          autoComplete="off"
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          placeholder="Bootstrap admin key"
          required
          minLength={8}
        />
        <div style={{ height: 12 }} />
        <button className="btn" type="submit" disabled={busy}>
          {busy ? "Checking key…" : "Continue"}
        </button>
      </form>
    </div>
  );
}
