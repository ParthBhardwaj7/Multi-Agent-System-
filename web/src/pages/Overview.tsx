import { useEffect, useState } from "react";
import { overview } from "../api";

interface Dep {
  name: string;
  status: string;
  latency_ms: number | null;
}

interface OverviewData {
  principal: { user_id: string; role: string };
  counts: { conversations: number; messages: number; memories: number; agent_runs: number };
  runs_by_agent: Array<{ agent: string; status: string; count: number }>;
  intents: Array<{ intent: string; count: number }>;
  dependencies: Dep[];
}

export function OverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    overview()
      .then((value) => setData(value as unknown as OverviewData))
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Overview</h2>
          <p>Live counts from your conversations, agent runs, and dependency checks. Nothing here is sampled.</p>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      {!data && !error ? (
        <div className="card">
          <div className="skeleton" />
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      ) : null}
      {data ? (
        <div className="grid" style={{ gap: 14 }}>
          <div className="grid grid-4">
            <Stat label="Conversations" value={data.counts.conversations} />
            <Stat label="Messages" value={data.counts.messages} />
            <Stat label="Agent runs" value={data.counts.agent_runs} />
            <Stat label="Saved facts" value={data.counts.memories} />
          </div>
          <div className="grid grid-2">
            <section className="card">
              <h3>Dependencies</h3>
              <div className="row">
                {data.dependencies.map((item) => (
                  <span key={item.name} className={`pill ${item.status === "ok" || item.status === "configured" ? "ok" : "bad"}`}>
                    {item.name}: {item.status}
                    {item.latency_ms != null ? ` · ${item.latency_ms} ms` : ""}
                  </span>
                ))}
              </div>
              <p className="faint">Source: PostgreSQL, Redis, and process configuration at page load.</p>
            </section>
            <section className="card">
              <h3>Routing outcomes</h3>
              {data.intents.length === 0 ? <p className="muted">No agent runs yet. Send a message in the playground.</p> : null}
              <div className="row">
                {data.intents.map((item) => (
                  <span key={item.intent} className="pill">
                    {item.intent} · {item.count}
                  </span>
                ))}
              </div>
              <div style={{ height: 10 }} />
              {data.runs_by_agent.map((item) => (
                <div key={`${item.agent}-${item.status}`} className="mono">
                  {item.agent} / {item.status} · {item.count}
                </div>
              ))}
            </section>
          </div>
        </div>
      ) : null}
    </>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <section className="card">
      <h3>{label}</h3>
      <div className="stat">{value}</div>
    </section>
  );
}
