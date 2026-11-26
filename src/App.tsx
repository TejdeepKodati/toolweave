import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createSession,
  deleteMemoryFact,
  fetchHealth,
  fetchSessionDetail,
  fetchSessions,
  runAgentTurn,
  upsertMemoryFact,
} from "./api";
import { InspectorPane } from "./components/InspectorPane";
import { MemoryBankView } from "./components/MemoryBankView";
import { NavigationRail } from "./components/NavigationRail";
import { RagCorpusView } from "./components/RagCorpusView";
import { RuntimeModal } from "./components/RuntimeModal";
import { SchemaContractsView } from "./components/SchemaContractsView";
import { StatusBar } from "./components/StatusBar";
import { ThreadPane } from "./components/ThreadPane";
import type {
  ContractName,
  HealthResponse,
  InspectorTab,
  LlmRuntimeConfig,
  MemoryCategory,
  MemoryFactRecord,
  MessageRecord,
  NavView,
  SessionSummary,
} from "./types";

const DEFAULT_RUNTIME_CONFIG: LlmRuntimeConfig = {
  mode: "local",
  provider: "openai",
  apiKey: "",
  model: "gpt-4o-mini",
  baseUrl: "https://api.openai.com/v1",
};

function loadSavedRuntimeConfig(): LlmRuntimeConfig {
  try {
    const raw = window.sessionStorage.getItem("toolweave_runtime_config");
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<LlmRuntimeConfig>;
      return { ...DEFAULT_RUNTIME_CONFIG, ...parsed };
    }
  } catch {
    // ignore storage restriction
  }
  return DEFAULT_RUNTIME_CONFIG;
}

export function App() {
  const [activeView, setActiveView] = useState<NavView>("studio");
  const [mobileStudioPane, setMobileStudioPane] = useState<"thread" | "inspector">("thread");
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("trace");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("");
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [memoryFacts, setMemoryFacts] = useState<MemoryFactRecord[]>([]);
  const [activeSchema, setActiveSchema] = useState<ContractName>("ActionPlanContract");

  const [focusedMessageId, setFocusedMessageId] = useState<number | null>(null);
  const [highlightedChunkId, setHighlightedChunkId] = useState<string | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [runtimeModalOpen, setRuntimeModalOpen] = useState(false);
  const [runtimeConfig, setRuntimeConfig] = useState<LlmRuntimeConfig>(loadSavedRuntimeConfig);

  const loadSession = useCallback(async (sessionId: string) => {
    const detail = await fetchSessionDetail(sessionId);
    setActiveSessionId(detail.session.session_id);
    setActiveSchema(detail.session.active_schema);
    setMessages(detail.messages);
    setMemoryFacts(detail.memory_facts);
    const assistantTurns = detail.messages.filter((m) => m.role === "assistant");
    setFocusedMessageId(
      assistantTurns.length > 0 ? assistantTurns[assistantTurns.length - 1].id : null
    );
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      try {
        const [h, sessList] = await Promise.all([fetchHealth(), fetchSessions()]);
        if (cancelled) return;
        setHealth(h);
        setSessions(sessList);
        if (sessList.length > 0) {
          await loadSession(sessList[0].session_id);
        } else {
          const created = await createSession("Architecture Session", "ActionPlanContract");
          if (cancelled) return;
          setSessions([created]);
          await loadSession(created.session_id);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMessage(err instanceof Error ? err.message : "Failed to initialize ToolWeave.");
        }
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [loadSession]);

  const activeSession = useMemo(
    () => sessions.find((s) => s.session_id === activeSessionId) ?? null,
    [sessions, activeSessionId]
  );

  const focusedMessage = useMemo(() => {
    const assistantMsgs = messages.filter((m) => m.role === "assistant");
    if (assistantMsgs.length === 0) return null;
    if (focusedMessageId !== null) {
      const exact = assistantMsgs.find((m) => m.id === focusedMessageId);
      if (exact) return exact;
    }
    return assistantMsgs[assistantMsgs.length - 1];
  }, [messages, focusedMessageId]);

  const lastLatencyMs = useMemo(() => {
    const assistantMsgs = messages.filter((m) => m.role === "assistant");
    if (assistantMsgs.length === 0) return null;
    return assistantMsgs[assistantMsgs.length - 1].latency_ms;
  }, [messages]);

  const activeMemoryCount = useMemo(
    () => memoryFacts.filter((f) => f.status === "active").length,
    [memoryFacts]
  );

  const isByokActive = runtimeConfig.mode === "byok" && Boolean(runtimeConfig.apiKey.trim());
  const isServerLive = Boolean(health && health.runtime_mode.startsWith("Live LLM"));
  const isLiveMode = isByokActive || isServerLive;
  const runtimeLabel = isByokActive
    ? `Live LLM (${runtimeConfig.provider}:${runtimeConfig.model})`
    : health?.runtime_mode ?? "Local Deterministic Planner";

  const handleSaveRuntimeConfig = (next: LlmRuntimeConfig) => {
    setRuntimeConfig(next);
    try {
      window.sessionStorage.setItem("toolweave_runtime_config", JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
  };

  const handleCreateSession = async () => {
    setErrorMessage(null);
    try {
      const created = await createSession(undefined, activeSchema);
      setSessions((prev) => [created, ...prev]);
      await loadSession(created.session_id);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to create session.");
    }
  };

  const handleSelectSession = async (sessionId: string) => {
    setErrorMessage(null);
    try {
      await loadSession(sessionId);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load session.");
    }
  };

  const handleSendPrompt = async (text: string, overrideSchema?: ContractName) => {
    setErrorMessage(null);
    setIsRunning(true);
    const chosenSchema = overrideSchema ?? activeSchema;
    if (overrideSchema) {
      setActiveSchema(overrideSchema);
    }
    try {
      const res = await runAgentTurn(
        {
          sessionId: activeSessionId || undefined,
          message: text,
          activeSchema: chosenSchema,
        },
        runtimeConfig
      );
      setActiveSessionId(res.session.session_id);
      setActiveSchema(res.session.active_schema);
      setSessions((prev) => {
        const filtered = prev.filter((s) => s.session_id !== res.session.session_id);
        return [res.session, ...filtered];
      });
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      setMemoryFacts(res.memory_facts);
      setFocusedMessageId(res.assistant_message.id);
      setHighlightedChunkId(null);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Agent execution failed.");
    } finally {
      setIsRunning(false);
    }
  };

  const handleAddMemory = async (payload: {
    category: MemoryCategory;
    fact_key: string;
    fact_value: string;
  }) => {
    if (!activeSessionId) return;
    await upsertMemoryFact(activeSessionId, payload);
    const [detail, refreshedSessions] = await Promise.all([
      fetchSessionDetail(activeSessionId),
      fetchSessions(),
    ]);
    setMemoryFacts(detail.memory_facts);
    setSessions(refreshedSessions);
  };

  const handleDeleteMemory = async (factId: number) => {
    if (!activeSessionId) return;
    await deleteMemoryFact(activeSessionId, factId);
    const [detail, refreshedSessions] = await Promise.all([
      fetchSessionDetail(activeSessionId),
      fetchSessions(),
    ]);
    setMemoryFacts(detail.memory_facts);
    setSessions(refreshedSessions);
  };

  const handleSelectCitation = (msgId: number, chunkId: string) => {
    setFocusedMessageId(msgId);
    setHighlightedChunkId(chunkId);
    setInspectorTab("citations");
    setMobileStudioPane("inspector");
  };

  const handleFocusMessage = (msgId: number) => {
    setFocusedMessageId(msgId);
    setHighlightedChunkId(null);
  };

  return (
    <div className="flex h-screen min-h-screen w-full flex-col overflow-hidden bg-[#0B1210] text-[#E8EFEA]">
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <NavigationRail
          activeView={activeView}
          onSelectView={setActiveView}
          onOpenRuntimeModal={() => setRuntimeModalOpen(true)}
          isLiveMode={isLiveMode}
        />

        <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          {activeView === "studio" && (
            <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
              {/* Mobile (<968px) Thread / Inspector Switcher */}
              <div className="flex shrink-0 border-b border-[#263832] bg-[#121C19] p-1.5 studio:hidden">
                <div
                  role="group"
                  aria-label="Mobile workspace view switcher"
                  className="grid w-full grid-cols-2 gap-1 rounded border border-[#263832] bg-[#0B1210] p-0.5"
                >
                  <button
                    type="button"
                    onClick={() => setMobileStudioPane("thread")}
                    className={`rounded py-1.5 text-xs font-medium transition-colors ${
                      mobileStudioPane === "thread"
                        ? "bg-[#D4A037] text-[#0B1210]"
                        : "text-[#93A89E] hover:text-[#E8EFEA]"
                    }`}
                  >
                    Thread ({messages.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setMobileStudioPane("inspector")}
                    className={`rounded py-1.5 text-xs font-medium transition-colors ${
                      mobileStudioPane === "inspector"
                        ? "bg-[#D4A037] text-[#0B1210]"
                        : "text-[#93A89E] hover:text-[#E8EFEA]"
                    }`}
                  >
                    Inspector ({focusedMessage?.trace.length ?? 0} steps)
                  </button>
                </div>
              </div>

              {/* Desktop Two-Pane Studio / Mobile Toggled Pane */}
              <div className="flex min-h-0 flex-1 overflow-hidden">
                <div
                  className={`min-h-0 min-w-0 flex-1 flex-col ${
                    mobileStudioPane === "thread" ? "flex" : "hidden studio:flex"
                  }`}
                >
                  <ThreadPane
                    sessions={sessions}
                    activeSession={activeSession}
                    messages={messages}
                    memoryFacts={memoryFacts}
                    activeSchema={activeSchema}
                    runtimeLabel={runtimeLabel}
                    isLiveMode={isLiveMode}
                    isRunning={isRunning}
                    focusedMessageId={focusedMessage?.id ?? null}
                    errorMessage={errorMessage}
                    onSelectSession={(sid) => void handleSelectSession(sid)}
                    onCreateSession={() => void handleCreateSession()}
                    onChangeSchema={setActiveSchema}
                    onOpenRuntimeModal={() => setRuntimeModalOpen(true)}
                    onFocusMessage={handleFocusMessage}
                    onSelectCitation={handleSelectCitation}
                    onSendPrompt={handleSendPrompt}
                  />
                </div>

                <div
                  className={`min-h-0 w-full studio:w-[440px] studio:shrink-0 flex-col ${
                    mobileStudioPane === "inspector" ? "flex" : "hidden studio:flex"
                  }`}
                >
                  <InspectorPane
                    activeTab={inspectorTab}
                    onSelectTab={setInspectorTab}
                    focusedMessage={focusedMessage}
                    memoryFacts={memoryFacts}
                    highlightedChunkId={highlightedChunkId}
                    onAddMemory={handleAddMemory}
                    onDeleteMemory={handleDeleteMemory}
                  />
                </div>
              </div>
            </div>
          )}

          {activeView === "memory" && (
            <MemoryBankView
              activeSession={activeSession}
              sessions={sessions}
              memoryFacts={memoryFacts}
              onSelectSession={(sid) => void handleSelectSession(sid)}
              onAddMemory={handleAddMemory}
              onDeleteMemory={handleDeleteMemory}
            />
          )}

          {activeView === "rag" && <RagCorpusView />}

          {activeView === "schemas" && (
            <SchemaContractsView
              activeSchema={activeSchema}
              onSelectActiveSchema={(s) => {
                setActiveSchema(s);
                setActiveView("studio");
              }}
            />
          )}
        </main>
      </div>

      <StatusBar
        sessionId={activeSessionId}
        activeMemoryCount={activeMemoryCount}
        lastLatencyMs={lastLatencyMs}
        healthy={health?.status === "ok"}
      />

      <RuntimeModal
        open={runtimeModalOpen}
        config={runtimeConfig}
        serverDefaultLabel={health?.runtime_mode ?? "Local Deterministic Planner"}
        onSave={handleSaveRuntimeConfig}
        onClose={() => setRuntimeModalOpen(false)}
      />
    </div>
  );
}

export default App;
