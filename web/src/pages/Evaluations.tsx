import { useEffect, useState } from "react";
import { evaluations } from "../api";

interface Failure {
  id: string;
  category: string;
  query: string;
  expected_intent: string;
  predicted_intent: string;
  selected_agent: string;
}

export function EvaluationsPage() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    evaluations()
      .then(setData)
      .catch((err: Error) => setError(err.message));
  }, []);

  const summary = (data?.summary as { overall?: Record<string, number>; router?: string; total_cases?: number; by_category?: Record<string, { total: number; routing_accuracy: number }> } | undefined);
  const failures = (data?.failure_sample as Failure[] | undefined) ?? [];

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Evaluations</h2>
          <p>The latest recorded evaluation file on disk. It is labeled with the router that produced it.</p>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      {!data && !error ? <div className="card"><div className="skeleton" /></div> : null}
      {data && !data.available ? <div className="card empty">No evaluation file found.</div> : null}
      {summary?.overall ? (
        <div className="grid">
          <div className="banner info">
            {String(data?.note)} · source {String(data?.source)} · router {summary.router} · {summary.total_cases} cases · failures {String(data?.failure_count)}
          </div>
          <div className="grid grid-4">
            <Metric label="Routing accuracy" value={summary.overall.routing_accuracy} />
            <Metric label="Fallback accuracy" value={summary.overall.fallback_accuracy} />
            <Metric label="Tool selection" value={summary.overall.tool_selection_accuracy} />
            <Metric label="Adversarial flagged" value={summary.overall.adversarial_flagged_rate} />
          </div>
          <section className="card">
            <h3>By category</h3>
            <table>
              <thead><tr><th>Category</th><th>Cases</th><th>Routing accuracy</th></tr></thead>
              <tbody>
                {Object.entries(summary.by_category ?? {}).map(([name, value]) => (
                  <tr key={name}>
                    <td>{name}</td>
                    <td>{value.total}</td>
                    <td>{Math.round(value.routing_accuracy * 1000) / 10}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h3>Missed routes</h3>
            {failures.length === 0 ? <p className="muted">No missed routes in this file.</p> : null}
            <table>
              <thead><tr><th>Id</th><th>Expected</th><th>Predicted</th><th>Query</th></tr></thead>
              <tbody>
                {failures.map((item) => (
                  <tr key={item.id}>
                    <td className="mono">{item.id}</td>
                    <td>{item.expected_intent}</td>
                    <td>{item.predicted_intent}</td>
                    <td>{item.query}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      ) : null}
    </>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <section className="card">
      <h3>{label}</h3>
      <div className="stat">{Math.round(value * 1000) / 10}%</div>
    </section>
  );
}
