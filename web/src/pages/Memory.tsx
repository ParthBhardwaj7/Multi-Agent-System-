import { useEffect, useState } from "react";
import { memories, recall } from "../api";

interface Fact {
  id: string;
  kind: string;
  content: string;
  embedding_model: string | null;
  embedding_dimensions: number;
  conversation_id: string | null;
  created_at: string;
}

interface Hit {
  content: string;
  kind: string;
  score: number;
}

export function MemoryPage() {
  const [items, setItems] = useState<Fact[]>([]);
  const [query, setQuery] = useState("shipping method");
  const [hits, setHits] = useState<Hit[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    memories()
      .then((data) => setItems(data.items as unknown as Fact[]))
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Memory</h2>
          <p>
            Explicit “remember …” facts stored for your user. Vectors are not shown. Scores come from the same
            retrieval the chat turn uses.
          </p>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      <div className="split">
        <section className="card">
          <h3>Saved facts</h3>
          {items.length === 0 ? (
            <div className="empty">None yet. In the playground, say “Remember that …”.</div>
          ) : null}
          {items.map((item) => (
            <article key={item.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--line)" }}>
              <div>{item.content}</div>
              <div className="faint">
                {item.kind} · {item.embedding_model ?? "no model"} · {item.embedding_dimensions} dims ·{" "}
                {item.created_at?.slice(0, 19)}
              </div>
            </article>
          ))}
        </section>
        <section className="card">
          <h3>Semantic recall</h3>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setBusy(true);
              recall(query)
                .then((data) => setHits(data.items as unknown as Hit[]))
                .catch((err: Error) => setError(err.message))
                .finally(() => setBusy(false));
            }}
          >
            <label htmlFor="recall">Query</label>
            <input id="recall" value={query} onChange={(event) => setQuery(event.target.value)} />
            <div style={{ height: 8 }} />
            <button className="btn" type="submit" disabled={busy}>
              {busy ? "Searching…" : "Recall"}
            </button>
          </form>
          <div style={{ height: 12 }} />
          {hits.length === 0 ? <p className="muted">No matches above the score threshold yet.</p> : null}
          {hits.map((hit, index) => (
            <div key={`${hit.content}-${index}`} className="detail">
              <div>{hit.content}</div>
              <div className="faint">{hit.kind} · score {hit.score}</div>
            </div>
          ))}
        </section>
      </div>
    </>
  );
}
