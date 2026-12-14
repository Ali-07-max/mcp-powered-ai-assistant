import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Activity,
  Bot,
  Check,
  ChevronRight,
  Database,
  FileSpreadsheet,
  Globe,
  LoaderCircle,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Terminal,
  User,
  Wrench,
  X,
} from "lucide-react";
import "./App.css";

const API = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

type Conversation = {
  id: string;
  title: string;
  updated_at: string;
  last_message: string | null;
};

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  provider?: string;
  executedTools?: string[];
  toolRounds?: number;
  isError?: boolean;
};

type Status = {
  status: string;
  mcp_connected: boolean;
  connected_servers: string[];
  provider_configured: boolean;
  available_providers: string[];
};

type Tool = {
  name: string;
  server: string;
  description: string;
};

type ConversationDetails = {
  id: string;
  title: string;
  messages: {
    id: string;
    role: string;
    content: string;
  }[];
};

type ChatResult = {
  conversation_id: string;
  response: string;
  provider: string;
  tool_rounds: number;
  executed_tools: string[];
};

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  const body = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `Request failed (${response.status})`,
    );
  }

  return body as T;
}

const servers = [
  { id: "demo", label: "Demo tools", icon: Terminal },
  { id: "postgres", label: "PostgreSQL", icon: Database },
  { id: "crm", label: "CRM", icon: Globe },
  { id: "google_sheets", label: "Google Sheets", icon: FileSpreadsheet },
  { id: "slack", label: "Slack", icon: MessageSquare },
];

const suggestions = [
  {
    title: "Sales performance",
    description: "Analyze November 2026 sales by region.",
    prompt: "Analyze November 2026 sales performance by region.",
    icon: Activity,
  },
  {
    title: "Customer intelligence",
    description: "Explore customers and open opportunities.",
    prompt: "Show our open sales opportunities and summarize them.",
    icon: User,
  },
  {
    title: "Cross-source analysis",
    description: "Compare figures across connected systems.",
    prompt:
      "Compare November sales figures in PostgreSQL and Google Sheets.",
    icon: FileSpreadsheet,
  },
];

function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [tools, setTools] = useState<Tool[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showTools, setShowTools] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  async function refreshDashboard() {
    setRefreshing(true);

    const [statusResult, toolsResult, conversationsResult] =
      await Promise.allSettled([
        api<Status>("/api/status"),
        api<Tool[]>("/api/tools"),
        api<Conversation[]>("/api/conversations?limit=50"),
      ]);

    if (statusResult.status === "fulfilled") {
      setStatus(statusResult.value);
    } else {
      setStatus(null);
      setError("Cannot reach the backend. Start the application launcher.");
    }

    if (toolsResult.status === "fulfilled") {
      setTools(toolsResult.value);
    }

    if (conversationsResult.status === "fulfilled") {
      setConversations(conversationsResult.value);
    }

    setRefreshing(false);
  }

  useEffect(() => {
    let active = true;

    async function load() {
      const [statusResult, toolsResult, conversationsResult] =
        await Promise.allSettled([
          api<Status>("/api/status"),
          api<Tool[]>("/api/tools"),
          api<Conversation[]>("/api/conversations?limit=50"),
        ]);

      if (!active) return;

      if (statusResult.status === "fulfilled") {
        setStatus(statusResult.value);
      } else {
        setError("Cannot reach the backend. Start the application launcher.");
      }

      if (toolsResult.status === "fulfilled") {
        setTools(toolsResult.value);
      }

      if (conversationsResult.status === "fulfilled") {
        setConversations(conversationsResult.value);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  function newConversation() {
    setConversationId(null);
    setMessages([]);
    setInput("");
    setError("");
  }

  async function openConversation(id: string) {
    if (loading) return;

    setError("");

    try {
      const conversation = await api<ConversationDetails>(
        `/api/conversations/${id}`,
      );

      setConversationId(id);
      setMessages(
        conversation.messages
          .filter(
            (message) =>
              message.role === "user" || message.role === "assistant",
          )
          .map((message) => ({
            id: message.id,
            role: message.role as "user" | "assistant",
            content: message.content,
          })),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load conversation.",
      );
    }
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const prompt = input.trim();
    if (!prompt || loading) return;

    setInput("");
    setError("");
    setLoading(true);

    setMessages((current) => [
      ...current,
      {
        id: crypto.randomUUID(),
        role: "user",
        content: prompt,
      },
    ]);

    try {
      const result = await api<ChatResult>("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          conversation_id: conversationId ?? undefined,
        }),
      });

      setConversationId(result.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.response,
          provider: result.provider,
          executedTools: result.executed_tools,
          toolRounds: result.tool_rounds,
        },
      ]);

      const updated = await api<Conversation[]>(
        "/api/conversations?limit=50",
      );
      setConversations(updated);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Assistant request failed.";

      setError(message);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: message,
          isError: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  const connected = new Set(status?.connected_servers ?? []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Sparkles size={20} />
          </div>
          <div>
            <strong>Northstar</strong>
            <span>Enterprise AI</span>
          </div>
          <small>v0.1</small>
        </div>

        <button className="new-chat" onClick={newConversation}>
          <Plus size={17} />
          New conversation
        </button>

        <div className="side-section">
          <div className="side-label">WORKSPACE</div>
          <button className="side-link selected">
            <MessageSquare size={16} />
            AI Assistant
            <ChevronRight size={15} className="side-trailing" />
          </button>
          <button
            className="side-link"
            onClick={() => setShowTools((value) => !value)}
          >
            <Wrench size={16} />
            Connected tools
            <span className="side-count">{tools.length}</span>
          </button>

          {showTools && (
            <div className="tool-list">
              {tools.map((tool) => (
                <div className="tool-item" key={tool.name}>
                  <span className="tool-dot" />
                  <span title={tool.name}>{tool.name}</span>
                </div>
              ))}
              {tools.length === 0 && <small>No tools discovered.</small>}
            </div>
          )}
        </div>

        <div className="side-section history-section">
          <div className="side-label">RECENT CONVERSATIONS</div>
          <div className="history-list">
            {conversations.map((conversation) => (
              <button
                key={conversation.id}
                className={`history-link ${
                  conversationId === conversation.id ? "active" : ""
                }`}
                onClick={() => void openConversation(conversation.id)}
                disabled={loading}
                title={conversation.title}
              >
                <MessageSquare size={14} />
                <span>{conversation.title}</span>
              </button>
            ))}
            {conversations.length === 0 && (
              <p className="empty-history">Your conversations will appear here.</p>
            )}
          </div>
        </div>

        <div className="sidebar-footer">
          <div className="infrastructure">
            <div className="infra-heading">
              <span className={`indicator ${status?.mcp_connected ? "on" : ""}`} />
              MCP infrastructure
              <span className="infra-state">
                {status?.mcp_connected ? "Online" : "Offline"}
              </span>
            </div>
            <div className="server-grid">
              {servers.map((server) => {
                const Icon = server.icon;
                return (
                  <div className="server-item" key={server.id}>
                    <Icon size={13} />
                    <span>{server.label}</span>
                    <i className={connected.has(server.id) ? "on" : ""} />
                  </div>
                );
              })}
            </div>
          </div>
          <div className="user-profile">
            <div className="user-avatar">AH</div>
            <div>
              <strong>Workspace user</strong>
              <span>Local development</span>
            </div>
            <ShieldCheck size={17} />
          </div>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <ChevronRight size={14} /> <strong>AI Assistant</strong>
          </div>
          <div className="topbar-actions">
            <div className="provider-status">
              <span
                className={`indicator ${
                  status?.provider_configured ? "on" : ""
                }`}
              />
              {status?.provider_configured
                ? status.available_providers.join(" / ")
                : "No model configured"}
            </div>
            <button
              className="refresh-button"
              onClick={() => void refreshDashboard()}
              disabled={refreshing}
              title="Refresh status"
            >
              <RefreshCw size={16} className={refreshing ? "rotating" : ""} />
            </button>
          </div>
        </header>

        <section className="workspace">
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="welcome-symbol">
                <Sparkles size={25} />
              </div>
              <div className="overline">ENTERPRISE INTELLIGENCE PLATFORM</div>
              <h1>
                Understand your business.
                <br />
                <span>Ask questions. Get answers.</span>
              </h1>
              <p className="welcome-copy">
                Explore your business data through one assistant. Connect sales,
                CRM, spreadsheets and team knowledge to get useful answers
                grounded in your own systems.
              </p>

              <div className="suggestions">
                {suggestions.map((suggestion) => {
                  const Icon = suggestion.icon;
                  return (
                    <button
                      key={suggestion.title}
                      className="suggestion-card"
                      onClick={() => setInput(suggestion.prompt)}
                    >
                      <span className="suggestion-icon">
                        <Icon size={18} />
                      </span>
                      <strong>{suggestion.title}</strong>
                      <span>{suggestion.description}</span>
                      <ChevronRight size={15} className="suggestion-chevron" />
                    </button>
                  );
                })}
              </div>

              <div className="welcome-note">
                <ShieldCheck size={15} />
                Read-only integrations · Controlled tool execution
              </div>
            </div>
          ) : (
            <div className="messages">
              <div className="conversation-heading">
                <div>
                  <div className="overline">WORKSPACE / CONVERSATION</div>
                  <h2>
                    {conversations.find((item) => item.id === conversationId)
                      ?.title ?? "New conversation"}
                  </h2>
                </div>
                <button className="new-chat-small" onClick={newConversation}>
                  <Plus size={15} /> New chat
                </button>
              </div>

              {messages.map((message) => (
                <article className="message" key={message.id}>
                  <div
                    className={`message-avatar ${
                      message.role === "assistant" ? "assistant" : ""
                    }`}
                  >
                    {message.role === "assistant" ? (
                      <Bot size={18} />
                    ) : (
                      <User size={17} />
                    )}
                  </div>
                  <div className="message-body">
                    <div className="message-meta">
                      <strong>
                        {message.role === "assistant" ? "Assistant" : "You"}
                      </strong>
                      {message.provider && (
                        <span className="provider-tag">{message.provider}</span>
                      )}
                      {message.isError && (
                        <span className="error-tag">Error</span>
                      )}
                    </div>
                    <div className={`markdown ${message.isError ? "error-text" : ""}`}>
                      {message.role === "assistant" ? (
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>
                          {message.content}
                        </ReactMarkdown>
                      ) : (
                        <p>{message.content}</p>
                      )}
                    </div>

                    {message.executedTools &&
                      message.executedTools.length > 0 && (
                        <div className="execution">
                          <div className="execution-title">
                            <Check size={13} />
                            Used {message.executedTools.length} tool(s) in{" "}
                            {message.toolRounds} round(s)
                          </div>
                          <div className="execution-tools">
                            {message.executedTools.map((tool, index) => (
                              <span key={`${tool}-${index}`}>
                                <Wrench size={11} /> {tool}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                  </div>
                </article>
              ))}

              {loading && (
                <div className="message">
                  <div className="message-avatar assistant">
                    <Bot size={18} />
                  </div>
                  <div className="message-body">
                    <div className="message-meta">
                      <strong>Assistant</strong>
                      <span className="working">
                        <LoaderCircle size={13} /> Working
                      </span>
                    </div>
                    <div className="loading-dots">
                      <i />
                      <i />
                      <i />
                    </div>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </section>

        <footer className="composer-area">
          {error && (
            <div className="error-banner">
              <span>{error}</span>
              <button onClick={() => setError("")} aria-label="Dismiss">
                <X size={14} />
              </button>
            </div>
          )}
          <form className="composer" onSubmit={sendMessage}>
            <textarea
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything about your business data..."
              rows={2}
              disabled={loading}
              aria-label="Message"
            />
            <div className="composer-bottom">
              <span>
                <ShieldCheck size={14} /> Secure tool execution
                <span className="separator" />
                Enter to send · Shift + Enter for new line
              </span>
              <button
                type="submit"
                className="send-button"
                disabled={!input.trim() || loading}
                aria-label="Send message"
              >
                {loading ? (
                  <LoaderCircle size={17} className="rotating" />
                ) : (
                  <Send size={17} />
                )}
              </button>
            </div>
          </form>
          <div className="disclaimer">
            AI responses can make mistakes. Verify important figures against
            their source systems.
          </div>
        </footer>
      </main>
    </div>
  );
}

export default App;
