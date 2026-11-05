import { useEffect, useMemo, useState } from "react";
import {
  deleteConversation,
  getMessages,
  listConversations,
  sendChat,
  streamChat,
  type ChatMessage,
  type Conversation,
} from "../api";

type NodeStatus = "pending" | "running" | "completed" | "failed";

interface GraphNode {
  id: string;
  label: string;
  status: NodeStatus;
  detail: string;
}

const EXAMPLES = [
  { label: "General", text: "Hello. In one sentence, how does this assistant work?" },
  { label: "Search", text: "What is the latest news about reusable rockets?" },
  { label: "Database", text: "Look up the return policy in our documents." },
  { label: "Remember", text: "Remember that my preferred shipping method is express." },
];

const INITIAL: GraphNode[] = [
  { id: "start", label: "Start", status: "pending", detail: "Waiting for a turn." },
  { id: "router", label: "Router", status: "pending", detail: "Classifies intent." },
  { id: "policy", label: "Policy", status: "pending", detail: "Applies confidence and authorization." },
  { id: "specialist", label: "Specialist", status: "pending", detail: "Search, database, or general." },
  { id: "synthesizer", label: "Synthesizer", status: "pending", detail: "Writes the final answer." },
  { id: "end", label: "End", status: "pending", detail: "Turn persisted." },
];

export function PlaygroundPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | undefined>();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [transport, setTransport] = useState<"sse" | "json">("sse");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [nodes, setNodes] = useState<GraphNode[]>(INITIAL);
  const [selected, setSelected] = useState("router");
  const [controller, setController] = useState<AbortController | null>(null);
  const [live, setLive] = useState("");

  async function refreshList() {
    const data = await listConversations();
    setConversations(data.items);
  }

  useEffect(() => {
    refreshList().catch((err: Error) => setError(err.message));
  }, []);

  async function openConversation(id: string) {
    setActiveId(id);
    setError("");
    const data = await getMessages(id);
    setMessages(data.items);
    setLive("");
  }

  function patch(id: string, status: NodeStatus, detail?: string) {
    setNodes((current) =>
      current.map((node) =>
        node.id === id ? { ...node, status, detail: detail ?? node.detail } : node,
      ),
    );
  }

  function resetGraph() {
    setNodes(INITIAL.map((node) => ({ ...node })));
    setSelected("router");
  }

  async function submit() {
    const text = draft.trim();
    if (!text || busy) return;
    setBusy(true);
    setError("");
    setDraft("");
    resetGraph();
    const optimistic: ChatMessage = {
      id: `local-${Date.now()}`,
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
      metadata: {},
    };
    setMessages((current) => [...current, optimistic]);
    setLive("");
    try {
      if (transport === "json") {
        patch("start", "completed", "JSON turn accepted.");
        patch("router", "running", "Waiting for the full response.");
        const result = await sendChat(text, activeId);
        setActiveId(result.conversation_id);
        patch("router", "completed", `${result.intent} · ${Math.round(result.confidence * 100)}%`);
        patch("policy", "completed", result.selected_agent);
        patch("specialist", "completed", result.routed_to_specialist ? result.selected_agent : "general");
        patch("synthesizer", "completed", "Response returned.");
        patch("end", "completed", result.conversation_id);
        setLive("");
        await openConversation(result.conversation_id);
      } else {
        const abort = new AbortController();
        setController(abort);
        let assistant = "";
        let conversationId = activeId;
        await streamChat(
          text,
          activeId,
          (event, data) => {
            if (event === "request") patch("start", "completed", String(data.request_id ?? "started"));
            if (event === "router_started") {
              patch("start", "completed", "Graph started.");
              patch("router", "running", "Classifying…");
              setSelected("router");
            }
            if (event === "router_completed") {
              const intent = String(data.intent ?? "unknown");
              const confidence = Number(data.confidence ?? 0);
              patch("router", "completed", `${intent} · ${Math.round(confidence * 100)}%`);
            }
            if (event === "agent_started") {
              const agent = String(data.agent ?? "specialist");
              const reason = data.fallback_reason ? ` · ${String(data.fallback_reason)}` : "";
              patch("policy", "completed", `${agent}${reason}`);
              patch("specialist", "running", agent);
              setSelected("specialist");
            }
            if (event === "agent_completed") {
              patch("specialist", "completed", `${String(data.agent ?? "")} · ${String(data.status ?? "")}`);
              patch("synthesizer", "running", "Writing the answer…");
              setSelected("synthesizer");
            }
            if (event === "token") {
              assistant += String(data.content ?? "");
              setLive(assistant);
              patch("synthesizer", "running", "Streaming tokens.");
            }
            if (event === "error") {
              patch("synthesizer", "failed", String(data.message ?? "Turn failed"));
              setError(String(data.message ?? "Turn failed"));
            }
            if (event === "done") {
              if (data.error) patch("end", "failed", "Turn ended with an error.");
              else {
                patch("synthesizer", "completed", `${Number(data.latency_ms ?? 0)} ms`);
                patch("end", "completed", String(data.conversation_id ?? "persisted"));
              }
              if (typeof data.conversation_id === "string") {
                conversationId = data.conversation_id;
                setActiveId(data.conversation_id);
              }
            }
          },
          abort.signal,
        );
        setLive("");
        await refreshList();
        if (conversationId) await openConversation(conversationId);
        else {
          const list = await listConversations();
          if (list.items[0]) await openConversation(list.items[0].id);
        }
      }
      await refreshList();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        patch("end", "failed", "Cancelled by you.");
        setError("Stream cancelled.");
      } else {
        setError(err instanceof Error ? err.message : "Turn failed");
        patch("end", "failed", "The turn failed.");
      }
    } finally {
      setController(null);
      setBusy(false);
    }
  }

  const selectedNode = useMemo(
    () => nodes.find((node) => node.id === selected) ?? nodes[0],
    [nodes, selected],
  );

  return (
    <>
      <header className="topbar">
        <div>
          <h2>Playground</h2>
          <p>Real conversations against the orchestrator. The graph follows SSE events from this turn.</p>
        </div>
        <div className="row">
          <button className="btn-ghost" onClick={() => { setActiveId(undefined); setMessages([]); setLive(""); resetGraph(); }}>
            New conversation
          </button>
        </div>
      </header>
      {error ? <div className="banner">{error}</div> : null}
      <div className="playground">
        <aside className="conv-list" data-testid="conversation-list">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong>History</strong>
            <span className="faint">{conversations.length}</span>
          </div>
          {conversations.length === 0 ? <div className="empty">No conversations yet.</div> : null}
          {conversations.map((item) => (
            <button
              key={item.id}
              className={`conv ${item.id === activeId ? "active" : ""}`}
              onClick={() => openConversation(item.id).catch((err: Error) => setError(err.message))}
            >
              {item.title}
              <small>{item.message_count} messages · v{item.version}</small>
            </button>
          ))}
          {activeId ? (
            <button
              className="btn-danger"
              data-testid="delete-conversation"
              onClick={() => {
                deleteConversation(activeId)
                  .then(async () => {
                    setActiveId(undefined);
                    setMessages([]);
                    await refreshList();
                  })
                  .catch((err: Error) => setError(err.message));
              }}
            >
              Delete conversation
            </button>
          ) : null}
        </aside>
        <section className="thread">
          <div className="messages" data-testid="messages">
            {messages.length === 0 && !live ? (
              <div className="empty">Ask a question. Search, database, and general prompts are below.</div>
            ) : null}
            {messages.map((message) => (
              <article key={message.id} className={`bubble ${message.role === "user" ? "user" : "assistant"}`}>
                {message.content}
                {message.role === "assistant" && message.metadata?.intent ? (
                  <div className="meta">
                    {String(message.metadata.intent)} · {String(message.metadata.selected_agent ?? "")}
                    {message.metadata.fallback_reason ? ` · ${String(message.metadata.fallback_reason)}` : ""}
                  </div>
                ) : null}
              </article>
            ))}
            {busy && live ? (
              <article className="bubble assistant">
                {live}
                <div className="meta">streaming</div>
              </article>
            ) : null}
          </div>
          <form
            className="composer"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <div className="chips">
              {EXAMPLES.map((example) => (
                <button key={example.label} type="button" className="chip" onClick={() => setDraft(example.text)}>
                  {example.label}
                </button>
              ))}
            </div>
            <textarea
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Message the orchestrator"
              aria-label="Message"
              data-testid="composer"
            />
            <div className="composer-actions">
              <label className="row" style={{ width: "auto" }}>
                Transport
                <select
                  style={{ width: "auto" }}
                  value={transport}
                  onChange={(event) => setTransport(event.target.value as "sse" | "json")}
                >
                  <option value="sse">SSE stream</option>
                  <option value="json">JSON</option>
                </select>
              </label>
              <div className="row">
                {controller ? (
                  <button type="button" className="btn-danger" onClick={() => controller.abort()}>
                    Cancel
                  </button>
                ) : null}
                <button className="btn" type="submit" disabled={busy || !draft.trim()}>
                  {busy ? "Running…" : "Send"}
                </button>
              </div>
            </div>
          </form>
        </section>
        <aside className="graph-panel">
          <strong>This turn</strong>
          <p className="faint">Statuses come from router, policy, specialist, and token events.</p>
          <div className="graph" data-testid="turn-graph">
            {nodes.map((node, index) => (
              <div key={node.id} className={`node ${node.status}`}>
                <div className="rail">
                  <div className="dot" />
                  {index < nodes.length - 1 ? <div className="stem" /> : null}
                </div>
                <button className="node-body" data-testid={`graph-${node.id}`} style={{ background: "transparent", border: 0, textAlign: "left", padding: 0 }} onClick={() => setSelected(node.id)}>
                  <strong>{node.label}</strong>
                  <span>{node.status}</span>
                </button>
              </div>
            ))}
          </div>
          <div className="detail">
            <div className="faint">{selectedNode.label}</div>
            <div>{selectedNode.detail}</div>
          </div>
        </aside>
      </div>
    </>
  );
}
