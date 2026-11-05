import { useEffect, useState } from "react";
import { databaseView } from "../api";

interface DatabaseView {
  conversations: Array<{
    id: string;
    title: string;
    version: number;
    message_count: number;
    updated_at: string;
  }>;
  checkpoints: Array<{ thread_id: string; checkpoint_count: number; latest_at: string | null }>;
  demo_tables: Array<{ table: string; rows: number | null; status: string }>;
  note: string;
}

export function DatabasePage() {
  const [data, setData] = useState<DatabaseView | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    databaseView()
      .then((value) => setData(value as unknown as DatabaseView))
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Database inspector</h2>
          <p>Read-only metadata for your rows and the seeded documents and FAQs. There is no SQL console.</p>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      {!data && !error ? <div className="card"><div className="skeleton" /><div className="skeleton" /></div> : null}
      {data ? (
        <div className="grid">
          <div className="banner info">{data.note}</div>
          <div className="grid grid-2">
            {data.demo_tables.map((table) => (
              <section key={table.table} className="card">
                <h3>{table.table}</h3>
                <div className="stat">{table.rows ?? "—"}</div>
                <div className="faint">{table.status}</div>
              </section>
            ))}
          </div>
          <section className="card">
            <h3>Your conversations</h3>
            <table>
              <thead>
                <tr><th>Title</th><th>Messages</th><th>Version</th><th>Updated</th></tr>
              </thead>
              <tbody>
                {data.conversations.map((item) => (
                  <tr key={item.id}>
                    <td>{item.title}<div className="mono">{item.id}</div></td>
                    <td>{item.message_count}</td>
                    <td>{item.version}</td>
                    <td className="mono">{item.updated_at?.slice(0, 19)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h3>Checkpoint metadata</h3>
            {data.checkpoints.length === 0 ? <p className="muted">No checkpoints for your conversations yet.</p> : null}
            <table>
              <thead>
                <tr><th>Thread</th><th>Checkpoints</th><th>Latest</th></tr>
              </thead>
              <tbody>
                {data.checkpoints.map((item) => (
                  <tr key={item.thread_id}>
                    <td className="mono">{item.thread_id}</td>
                    <td>{item.checkpoint_count}</td>
                    <td className="mono">{item.latest_at?.slice(0, 19) ?? "—"}</td>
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
