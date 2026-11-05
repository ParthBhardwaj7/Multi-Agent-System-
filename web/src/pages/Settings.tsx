import { useEffect, useState } from "react";
import { health, runtimeConfig } from "../api";

export function SettingsPage() {
  const [config, setConfig] = useState<Record<string, unknown> | null>(null);
  const [live, setLive] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([runtimeConfig(), health()])
      .then(([cfg, status]) => {
        setConfig(cfg);
        setLive(status);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Settings</h2>
          <p>Runtime flags with secrets removed. API keys, JWTs, and database URLs are not returned.</p>
        </div>
        <a className="btn-ghost" href="/docs" target="_blank" rel="noreferrer">API docs</a>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      <div className="grid grid-2">
        <section className="card">
          <h3>Process</h3>
          <pre className="mono">{JSON.stringify(live, null, 2)}</pre>
        </section>
        <section className="card">
          <h3>Redacted configuration</h3>
          <pre className="mono" style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(config, null, 2)}</pre>
        </section>
      </div>
    </>
  );
}
