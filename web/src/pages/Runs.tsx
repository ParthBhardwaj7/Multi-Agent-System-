import { useEffect, useState } from "react";
import { runs } from "../api";

interface Run {
  id: string;
  conversation_id: string;
  conversation_title: string;
  agent: string;
  status: string;
  intent: string | null;
  confidence: number | null;
  latency_ms: number;
  prompt_version: string | null;
  error_type: string | null;
  created_at: string;
}

export function RunsPage() {
  const [items, setItems] = useState<Run[]>([]);
  const [total, setTotal] = useState(0);
  const [agent, setAgent] = useState("");
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Run | null>(null);

  function load(nextAgent = agent) {
    const params = nextAgent ? `?agent=${encodeURIComponent(nextAgent)}` : "";
    runs(params)
      .then((data) => {
        setItems(data.items as unknown as Run[]);
        setTotal(data.total);
      })
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load("");
    // initial load only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Agent runs</h2>
          <p>Persisted node executions for conversations you own. {total} recorded.</p>
        </div>
        <div className="row">
          <select
            data-testid="agent-filter"
            style={{ width: "auto" }}
            value={agent}
            onChange={(event) => {
              setAgent(event.target.value);
              load(event.target.value);
            }}
          >
            <option value="">All agents</option>
            <option value="router">router</option>
            <option value="search">search</option>
            <option value="database">database</option>
            <option value="general">general</option>
            <option value="synthesizer">synthesizer</option>
          </select>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      <div className="split">
        <section className="card" style={{ overflow: "auto" }}>
          {items.length === 0 ? <div className="empty">No runs match this filter.</div> : null}
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Agent</th>
                <th>Status</th>
                <th>Intent</th>
                <th>Latency</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id} className="clickable" onClick={() => setSelected(item)}>
                  <td className="mono">{item.created_at?.slice(11, 19)}</td>
                  <td>{item.agent}</td>
                  <td>
                    <span className={`pill ${item.status === "success" ? "ok" : "bad"}`}>{item.status}</span>
                  </td>
                  <td>{item.intent ?? "—"}</td>
                  <td>{Math.round(item.latency_ms)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <aside className="card" data-testid="run-detail">
          <h3>Run detail</h3>
          {!selected ? <p className="muted">Select a row. Inputs stay in the conversation; this record is the audit trail.</p> : null}
          {selected ? (
            <div className="grid">
              <div><span className="faint">Conversation</span><div>{selected.conversation_title}</div></div>
              <div><span className="faint">Conversation id</span><div className="mono">{selected.conversation_id}</div></div>
              <div><span className="faint">Prompt version</span><div>{selected.prompt_version ?? "—"}</div></div>
              <div><span className="faint">Confidence</span><div>{selected.confidence ?? "—"}</div></div>
              <div><span className="faint">Error</span><div>{selected.error_type ?? "none"}</div></div>
            </div>
          ) : null}
        </aside>
      </div>
    </>
  );
}
