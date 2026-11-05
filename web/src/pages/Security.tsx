import { useState } from "react";
import { securityProbes } from "../api";

interface Probe {
  name: string;
  expected: string;
  actual: string;
  passed: boolean;
  detail: string;
  parameters: string[];
}

export function SecurityPage() {
  const [probes, setProbes] = useState<Probe[]>([]);
  const [summary, setSummary] = useState("");
  const [authResult, setAuthResult] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function runProbes() {
    setBusy(true);
    setError("");
    try {
      const data = await securityProbes();
      setProbes((data.probes as Probe[]) ?? []);
      setSummary(`${String(data.passed)} / ${String(data.total)} passed · SQL executed: ${String(data.executed_sql)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Probe failed");
    } finally {
      setBusy(false);
    }
  }

  async function checkAuth() {
    setAuthResult("");
    const response = await fetch("/v1/auth/me");
    const body = await response.json().catch(() => ({}));
    const message = body?.error?.message || response.statusText;
    setAuthResult(`Missing credentials returned HTTP ${response.status}: ${message}`);
  }

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Security lab</h2>
          <p>
            Non-destructive checks against the query compiler, role gate, and authentication. No statement is sent
            to PostgreSQL from these probes.
          </p>
        </div>
        <div className="row">
          <button className="btn-ghost" onClick={() => void checkAuth()}>Check missing auth</button>
          <button className="btn" onClick={() => void runProbes()} disabled={busy}>
            {busy ? "Running…" : "Run probes"}
          </button>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      {authResult ? <div className="banner info" data-testid="auth-result">{authResult}</div> : null}
      {summary ? <p className="muted" data-testid="probe-summary">{summary}</p> : null}
      {probes.length === 0 ? <div className="card empty">Run the probe suite to see compiler verdicts.</div> : null}
      <div className="grid" data-testid="probe-results">
        {probes.map((probe) => (
          <article key={probe.name} className="card">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <strong>{probe.name}</strong>
              <span className={`pill ${probe.passed ? "ok" : "bad"}`}>{probe.passed ? "pass" : "fail"}</span>
            </div>
            <p className="muted">Expected {probe.expected} · actual {probe.actual}</p>
            <div className="mono">{probe.detail}</div>
            {probe.parameters.length ? <div className="faint">Bound parameters: {probe.parameters.join(", ")}</div> : null}
          </article>
        ))}
      </div>
    </>
  );
}
