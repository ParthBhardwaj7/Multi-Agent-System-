import { useEffect, useState } from "react";
import { metricFamilies, performanceHistory, ready } from "../api";

interface Scenario {
  name: string;
  users: number;
  duration_s: number;
  rps: number;
  errors_pct: number;
  p50_ms: number;
  p95_ms: number;
  p99_ms: number;
}

export function PerformancePage() {
  const [readyState, setReadyState] = useState<Record<string, unknown> | null>(null);
  const [families, setFamilies] = useState<Array<Record<string, unknown>>>([]);
  const [history, setHistory] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([ready(), metricFamilies(), performanceHistory()])
      .then(([health, metrics, perf]) => {
        setReadyState(health);
        setFamilies(metrics.families);
        setHistory(perf.historical as Record<string, unknown>);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  const scenarios = (history?.scenarios as Scenario[] | undefined) ?? [];

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Performance and health</h2>
          <p>Readiness and Prometheus counters are live for this process. The table below is a recorded FakeLLM benchmark.</p>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      <div className="grid">
        <section className="card">
          <h3>Live readiness</h3>
          <div className="mono">{readyState ? JSON.stringify(readyState) : "Loading…"}</div>
        </section>
        <section className="card">
          <h3>Live process metrics</h3>
          <p className="faint">Source: in-process Prometheus registry. Empty until this API process has served traffic.</p>
          {families.length === 0 ? <p className="muted">No matching samples yet.</p> : null}
          {families.map((family) => (
            <div key={String(family.name)} style={{ marginBottom: 10 }}>
              <strong className="mono">{String(family.name)}</strong>
              {((family.samples as Array<{ labels: Record<string, string>; value: number }>) ?? []).slice(0, 6).map((sample, index) => (
                <div key={index} className="mono">
                  {Object.entries(sample.labels).map(([key, value]) => `${key}=${value}`).join(" ") || "total"} · {sample.value}
                </div>
              ))}
            </div>
          ))}
        </section>
        <section className="card">
          <h3>Recorded benchmark</h3>
          <p className="muted">{String(history?.note ?? "")}</p>
          <p className="faint">Provider: {String(history?.provider ?? "")} · {String(history?.source ?? "")}</p>
          <table>
            <thead>
              <tr>
                <th>Scenario</th><th>Users</th><th>RPS</th><th>Errors</th><th>p50</th><th>p95</th><th>p99</th>
              </tr>
            </thead>
            <tbody>
              {scenarios.map((item) => (
                <tr key={item.name}>
                  <td>{item.name}</td>
                  <td>{item.users}</td>
                  <td>{item.rps}</td>
                  <td>{item.errors_pct}%</td>
                  <td>{item.p50_ms} ms</td>
                  <td>{item.p95_ms} ms</td>
                  <td>{item.p99_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </>
  );
}
