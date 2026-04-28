"use client";

import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import CodeMirror from "@uiw/react-codemirror";
import { autocompletion, type CompletionContext } from "@codemirror/autocomplete";
import { linter, type Diagnostic } from "@codemirror/lint";
import { EditorView } from "@codemirror/view";
import {
  Activity,
  Box,
  Braces,
  Play,
  Radar,
  RefreshCw,
  Terminal,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

const API_BASE = process.env.NEXT_PUBLIC_RGD_API ?? "http://127.0.0.1:8000";

type SpecSummary = {
  key: string;
  name: string;
  grammar: string;
  terminals: string[];
  probe_prefixes: string[];
  graph: DependencyGraph;
};

type DependencyGraph = {
  nodes: Array<{ id: string; label: string; examples?: string[] }>;
  edges: Array<{ id: string; source: string; target: string; weight: number }>;
};

type PrefixStatus = {
  prefix: string;
  reachable: boolean;
  complete: boolean;
  dead_end: boolean;
  next_terminals: string[];
  active_productions: string[];
  explored_states: number;
  expansions: number;
  truncated: boolean;
  graph: DependencyGraph;
  grammar: string;
  example_completions: string[];
};

type GenerationResult = {
  text: string;
  valid: boolean;
  steps: number;
  dead_end_prefixes: number;
  latency_ms: number;
  repair_attempts: number;
  trace: Array<{
    prefix: string;
    next_terminals: string[];
    complete: boolean;
    explored_states: number;
    truncated: boolean;
  }>;
};

type BenchmarkRow = {
  strategy: string;
  validity_rate: number;
  repair_attempts: number;
  average_generation_steps: number;
  dead_end_prefix_rate: number;
  latency_overhead_ms: number;
  examples: string[];
};

type BenchmarkResponse = {
  results: BenchmarkRow[];
  trials: number;
};

type ParseError = {
  line: number | null;
  message: string;
};

export function ReachabilityLabApp() {
  const [specs, setSpecs] = useState<SpecSummary[]>([]);
  const [selectedKey, setSelectedKey] = useState("json");
  const [grammarText, setGrammarText] = useState("");
  const [prefix, setPrefix] = useState("");
  const [status, setStatus] = useState<PrefixStatus | null>(null);
  const [generation, setGeneration] = useState<GenerationResult | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkResponse | null>(null);
  const [mode, setMode] = useState<"constrained" | "unconstrained">("constrained");
  const [loading, setLoading] = useState(false);
  const [apiState, setApiState] = useState<"connecting" | "ready" | "offline">("connecting");
  const [parseErrors, setParseErrors] = useState<ParseError[]>([]);

  const selectedSpec = specs.find((spec) => spec.key === selectedKey) ?? specs[0];
  const customGrammarText = useMemo(() => {
    if (!selectedSpec) {
      return grammarText;
    }
    return grammarText.trim() === selectedSpec.grammar.trim() ? undefined : grammarText;
  }, [grammarText, selectedSpec]);
  const activeGraph = status?.graph ?? selectedSpec?.graph;
  const grammarCompletions = useMemo(() => buildGrammarCompletions(grammarText), [grammarText]);
  const editorExtensions = useMemo(
    () => [
      grammarEditorTheme,
      autocompletion({
        override: [grammarCompletions],
        activateOnTyping: true,
      }),
      linter((view) => diagnosticsForEditor(view.state.doc.toString(), parseErrors)),
    ],
    [grammarCompletions, parseErrors],
  );

  useEffect(() => {
    fetch(`${API_BASE}/api/specs`)
      .then((response) => {
        if (!response.ok) {
          throw new Error(`API returned ${response.status}`);
        }
        return response.json() as Promise<{ specs: SpecSummary[] }>;
      })
      .then((payload) => {
        setSpecs(payload.specs);
        setSelectedKey(payload.specs[0]?.key ?? "json");
        setGrammarText(payload.specs[0]?.grammar ?? "");
        setPrefix(payload.specs[0]?.probe_prefixes[0] ?? "");
        setApiState("ready");
      })
      .catch(() => setApiState("offline"));
  }, []);

  useEffect(() => {
    if (!selectedSpec) {
      return;
    }

    const handle = window.setTimeout(() => {
      fetch(`${API_BASE}/api/prefix`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          spec: selectedSpec.key,
          prefix,
          grammar_text: customGrammarText,
        }),
      })
        .then(async (response) => {
          if (response.status === 422) {
            const payload = (await response.json()) as { detail?: ParseError[] };
            setParseErrors(payload.detail ?? []);
            setStatus(null);
            return;
          }
          if (!response.ok) {
            throw new Error(`API returned ${response.status}`);
          }
          const payload = (await response.json()) as PrefixStatus;
          setParseErrors([]);
          setStatus(payload);
        })
        .catch(() => setApiState("offline"));
    }, 120);

    return () => window.clearTimeout(handle);
  }, [customGrammarText, prefix, selectedSpec]);

  const runGeneration = useCallback(() => {
    if (!selectedSpec) {
      return;
    }
    setLoading(true);
    fetch(`${API_BASE}/api/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        spec: selectedSpec.key,
        constrained: mode === "constrained",
        seed: Date.now() % 997,
        grammar_text: customGrammarText,
      }),
    })
      .then((response) => response.json() as Promise<GenerationResult>)
      .then((payload) => {
        setGeneration(payload);
        setPrefix(payload.text);
      })
      .finally(() => setLoading(false));
  }, [customGrammarText, mode, selectedSpec]);

  const runBenchmark = useCallback(() => {
    if (!selectedSpec) {
      return;
    }
    setLoading(true);
    fetch(`${API_BASE}/api/benchmark`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        spec: selectedSpec.key,
        trials: 24,
        grammar_text: customGrammarText,
      }),
    })
      .then((response) => response.json() as Promise<BenchmarkResponse>)
      .then(setBenchmark)
      .finally(() => setLoading(false));
  }, [customGrammarText, selectedSpec]);

  return (
    <main className="h-screen overflow-hidden bg-[#080a0d] text-slate-100">
      <div className="grid h-screen min-h-0 grid-cols-[minmax(460px,560px)_1fr]">
        <aside className="flex min-h-0 flex-col border-r border-white/10 bg-[#0c1016]">
          <div className="flex-none border-b border-white/10 px-4 py-3">
            <div className="flex items-center gap-3">
              <div className="grid size-9 place-items-center rounded border border-cyan-300/30 bg-cyan-300/10 text-cyan-100">
                <Radar size={18} />
              </div>
              <div>
                <h1 className="text-lg font-semibold text-white">Reachability Lab</h1>
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">Formal control plane</p>
              </div>
            </div>
          </div>

          <div className="flex-none space-y-4 p-4">
            <section>
              <PanelLabel icon={<Box size={14} />} label="Scene" />
              <div className="mt-2 grid grid-cols-3 gap-2">
                {specs.map((spec) => (
                  <button
                    key={spec.key}
                    className={[
                      "min-h-10 rounded border px-3 py-2 text-left text-sm leading-tight transition",
                      selectedSpec?.key === spec.key
                        ? "border-cyan-300/40 bg-cyan-300/10 text-cyan-50"
                        : "border-white/10 bg-white/[0.035] text-slate-300 hover:border-white/20",
                    ].join(" ")}
                    type="button"
                    onClick={() => {
                      setSelectedKey(spec.key);
                      setGrammarText(spec.grammar);
                      setPrefix(spec.probe_prefixes[0] ?? "");
                      setGeneration(null);
                      setBenchmark(null);
                      setParseErrors([]);
                    }}
                  >
                    {spec.name}
                  </button>
                ))}
              </div>
            </section>

            <section>
              <PanelLabel icon={<Terminal size={14} />} label="Probe" />
              <input
                className="mt-2 h-9 w-full rounded border border-white/10 bg-black/30 px-3 font-mono text-sm text-white outline-none focus:border-cyan-300/50"
                value={prefix}
                onChange={(event) => setPrefix(event.target.value)}
                spellCheck={false}
              />
              <div className="mt-2 flex flex-wrap gap-2">
                {selectedSpec?.probe_prefixes.map((probe) => (
                  <button
                    key={probe}
                    className="rounded border border-white/10 bg-black/20 px-2 py-1 font-mono text-xs text-slate-400 hover:border-cyan-300/30 hover:text-cyan-100"
                    type="button"
                    onClick={() => setPrefix(probe)}
                  >
                    {probe || "ε"}
                  </button>
                ))}
              </div>
            </section>

            <section>
              <PanelLabel icon={<Play size={14} />} label="Sampler" />
              <div className="mt-2 grid grid-cols-4 gap-2">
                <button
                  className={toggleClass(mode === "constrained")}
                  type="button"
                  onClick={() => setMode("constrained")}
                >
                  Guided
                </button>
                <button
                  className={toggleClass(mode === "unconstrained")}
                  type="button"
                  onClick={() => setMode("unconstrained")}
                >
                  Free
                </button>
                <ActionButton
                  disabled={loading || !selectedSpec || parseErrors.length > 0}
                  onClick={runGeneration}
                  label="Generate"
                />
                <ActionButton
                  disabled={loading || !selectedSpec || parseErrors.length > 0}
                  onClick={runBenchmark}
                  label="Benchmark"
                />
              </div>
            </section>
          </div>

          <section className="flex min-h-0 flex-1 flex-col border-t border-white/10 p-4 pt-3">
            <div className="flex items-center justify-between">
              <PanelLabel icon={<Braces size={14} />} label="Grammar" />
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-500">
                  {customGrammarText ? "custom" : "demo"} · {grammarText.split(/\r?\n/).length} lines
                </span>
                <button
                  className="rounded border border-white/10 bg-black/20 px-2 py-1 text-xs text-slate-400 hover:border-cyan-300/30 hover:text-cyan-100"
                  type="button"
                  onClick={() => {
                    setGrammarText(selectedSpec?.grammar ?? "");
                    setParseErrors([]);
                  }}
                >
                  Reset
                </button>
              </div>
            </div>
            <div className="grammar-editor-shell mt-2 min-h-0 flex-1 overflow-hidden rounded border border-white/10 bg-[#080b10] shadow-inner">
                <CodeMirror
                  value={grammarText}
                  height="100%"
                  theme="dark"
                  basicSetup={{
                    autocompletion: false,
                    bracketMatching: true,
                    closeBrackets: true,
                    defaultKeymap: true,
                    foldGutter: true,
                    highlightActiveLine: true,
                    highlightSelectionMatches: true,
                    lineNumbers: true,
                    searchKeymap: true,
                  }}
                  extensions={editorExtensions}
                  className="h-full"
                  onChange={(value) => {
                    setGrammarText(value);
                    setGeneration(null);
                    setBenchmark(null);
                  }}
                />
            </div>
            <DiagnosticsPanel errors={parseErrors} />
          </section>
        </aside>

        <section className="grid min-h-0 min-w-0 grid-rows-[54px_1fr_180px]">
          <header className="flex items-center justify-between border-b border-white/10 bg-[#0b0f14] px-4">
            <div className="flex items-center gap-3">
              <span className="rounded border border-white/10 bg-white/[0.04] px-2 py-1 text-xs uppercase tracking-[0.16em] text-slate-400">
                Viewport
              </span>
              <span className="font-mono text-sm text-slate-300">
                {customGrammarText ? "<custom>" : selectedSpec ? `<${selectedSpec.key}>` : "<offline>"}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <StatusPill status={status} apiState={apiState} />
              <button
                className="grid size-8 place-items-center rounded border border-white/10 bg-white/[0.04] text-slate-300 hover:border-cyan-300/40 hover:text-cyan-100"
                type="button"
                aria-label="Refresh prefix"
                title="Refresh prefix"
                onClick={() => setPrefix((value) => value)}
              >
                <RefreshCw size={15} />
              </button>
            </div>
          </header>

          <div className="relative min-h-0 bg-[#07090c]">
            {activeGraph ? <DependencyViewport graph={activeGraph} status={status} /> : <OfflinePanel />}
            <Inspector
              status={status}
              generation={generation}
              specName={customGrammarText ? "custom grammar" : selectedSpec?.name ?? "grammar"}
            />
          </div>

          <ConsolePanel benchmark={benchmark} generation={generation} />
        </section>
      </div>
    </main>
  );
}

function DependencyViewport({ graph, status }: { graph: DependencyGraph; status: PrefixStatus | null }) {
  const { nodes, edges } = useMemo(() => toFlowElements(graph, status), [graph, status]);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      fitView
      fitViewOptions={{ padding: 0.28 }}
      minZoom={0.3}
      maxZoom={1.7}
      proOptions={{ hideAttribution: true }}
    >
      <Background color="rgba(148, 163, 184, 0.16)" gap={22} />
      <Controls
        className="viewport-controls"
        position="bottom-left"
        showInteractive={false}
      />
    </ReactFlow>
  );
}

function Inspector({
  status,
  generation,
  specName,
}: {
  status: PrefixStatus | null;
  generation: GenerationResult | null;
  specName: string;
}) {
  return (
    <aside className="absolute right-4 top-4 max-h-[calc(100%-32px)] w-[360px] overflow-auto rounded border border-white/10 bg-[#0c1016]/92 shadow-2xl backdrop-blur">
      <div className="border-b border-white/10 px-3 py-2 text-xs uppercase tracking-[0.16em] text-slate-500">
        Trace / Explanation
      </div>
      <div className="border-b border-white/10 p-3">
        <div className="mb-2 text-xs uppercase tracking-[0.16em] text-slate-500">Current prefix</div>
        <pre className="overflow-auto rounded border border-white/10 bg-black/25 p-2 font-mono text-xs text-slate-200">
          {status?.prefix ? status.prefix : "ε"}
        </pre>
        <p className="mt-3 text-sm leading-5 text-slate-300">
          {explainStatus(status, specName)}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-2 p-3">
        <HudStat label="Can complete?" value={status?.reachable ? "yes" : "no"} tone={status?.reachable ? "good" : "bad"} />
        <HudStat label="Already valid?" value={status?.complete ? "yes" : "no"} tone={status?.complete ? "good" : "neutral"} />
        <HudStat label="States" value={status?.explored_states ?? 0} tone="neutral" />
        <HudStat label="Next" value={status?.next_terminals.length ?? 0} tone="neutral" />
      </div>
      <div className="border-t border-white/10 p-3">
        <div className="mb-2 text-xs uppercase tracking-[0.16em] text-slate-500">Admissible frontier</div>
        <div className="flex max-h-24 flex-wrap gap-2 overflow-auto">
          {status?.next_terminals.length ? (
            status.next_terminals.map((token) => <TokenChip key={token} token={token} />)
          ) : (
            <span className="text-sm text-slate-500">No terminal frontier</span>
          )}
        </div>
      </div>
      <div className="border-t border-white/10 p-3">
        <div className="mb-2 text-xs uppercase tracking-[0.16em] text-slate-500">Example completions</div>
        <div className="grid gap-2">
          {status?.example_completions.length ? (
            status.example_completions.map((example) => (
              <pre
                key={example}
                className="overflow-auto rounded border border-white/10 bg-black/25 p-2 font-mono text-xs text-slate-300"
              >
                {example}
              </pre>
            ))
          ) : (
            <span className="text-sm text-slate-500">No short completion found in the analysis budget.</span>
          )}
        </div>
      </div>
      {generation ? (
        <div className="border-t border-white/10 p-3">
          <div className="mb-2 text-xs uppercase tracking-[0.16em] text-slate-500">Last emission</div>
          <pre className="max-h-24 overflow-auto whitespace-pre-wrap break-words font-mono text-xs leading-5 text-slate-300">
            {generation.text || "ε"}
          </pre>
        </div>
      ) : null}
    </aside>
  );
}

function ConsolePanel({
  benchmark,
  generation,
}: {
  benchmark: BenchmarkResponse | null;
  generation: GenerationResult | null;
}) {
  return (
    <footer className="border-t border-white/10 bg-[#0b0f14]">
      <div className="flex h-full">
        <div className="w-[280px] border-r border-white/10 p-3">
          <div className="mb-2 flex items-center gap-2 text-xs uppercase tracking-[0.16em] text-slate-500">
            <Activity size={13} />
            Run
          </div>
          <div className="grid grid-cols-2 gap-2">
            <HudStat label="Valid" value={generation?.valid ? "yes" : generation ? "no" : "-"} tone={generation?.valid ? "good" : "neutral"} />
            <HudStat label="Steps" value={generation?.steps ?? "-"} tone="neutral" />
            <HudStat label="Dead ends" value={generation?.dead_end_prefixes ?? "-"} tone={generation?.dead_end_prefixes ? "bad" : "neutral"} />
            <HudStat label="Latency" value={generation ? `${generation.latency_ms.toFixed(1)}ms` : "-"} tone="neutral" />
          </div>
        </div>

        <div className="min-w-0 flex-1 p-3">
          <div className="mb-2 text-xs uppercase tracking-[0.16em] text-slate-500">
            Benchmark console {benchmark ? `(${benchmark.trials} trials)` : ""}
          </div>
          {benchmark ? (
            <div className="grid grid-cols-3 gap-2">
              {benchmark.results.map((row) => (
                <div key={row.strategy} className="rounded border border-white/10 bg-white/[0.03] p-3">
                  <div className="mb-2 text-xs uppercase tracking-[0.14em] text-slate-400">
                    {row.strategy.replaceAll("_", " ")}
                  </div>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-400">
                    <span>validity</span>
                    <span className="text-right text-slate-100">{percent(row.validity_rate)}</span>
                    <span>repairs</span>
                    <span className="text-right text-slate-100">{row.repair_attempts.toFixed(2)}</span>
                    <span>steps</span>
                    <span className="text-right text-slate-100">{row.average_generation_steps.toFixed(1)}</span>
                    <span>dead-end</span>
                    <span className="text-right text-slate-100">{percent(row.dead_end_prefix_rate)}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded border border-white/10 bg-black/20 p-4 text-sm text-slate-500">
              Run a benchmark to compare free decoding, verifier repair, and reachability-guided control.
            </div>
          )}
        </div>
      </div>
    </footer>
  );
}

function toFlowElements(graph: DependencyGraph, status: PrefixStatus | null): { nodes: Node[]; edges: Edge[] } {
  const active = new Set<string>();
  status?.active_productions.forEach((production) => {
    const match = production.match(/^<([^>]+)>/);
    if (match) {
      active.add(match[1]);
    }
  });
  const largeGraph = graph.nodes.length > 36;
  const columns = Math.ceil(Math.sqrt(graph.nodes.length));
  const radius = Math.max(160, graph.nodes.length * 34);
  const center = { x: radius + 120, y: radius + 80 };

  return {
    nodes: graph.nodes.map((node, index) => {
      const angle = (Math.PI * 2 * index) / Math.max(1, graph.nodes.length) - Math.PI / 2;
      const isActive = active.has(node.id);
      const position = largeGraph
        ? {
            x: (index % columns) * 150,
            y: Math.floor(index / columns) * 92,
          }
        : {
            x: center.x + Math.cos(angle) * radius,
            y: center.y + Math.sin(angle) * radius,
          };

      return {
        id: node.id,
        position,
        data: {
          label: (
            <div className={largeGraph ? "min-w-[92px]" : "min-w-[110px]"} title={nodeTooltip(node)}>
              <div className="truncate font-mono text-xs text-white">{node.label}</div>
              <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-slate-500">
                {isActive ? "frontier" : "grammar"}
              </div>
            </div>
          ),
        },
        style: {
          background: isActive ? "rgba(8, 47, 73, 0.96)" : "rgba(15, 20, 28, 0.96)",
          border: `1px solid ${isActive ? "#67e8f9" : "#2b3544"}`,
          borderRadius: 6,
          color: "#e5edf7",
          padding: largeGraph ? 8 : 10,
        },
      };
    }),
    edges: graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: edge.source === edge.target ? "default" : "smoothstep",
      markerEnd: { type: MarkerType.ArrowClosed, color: "#64748b" },
      style: {
        stroke: active.has(edge.source) ? "#67e8f9" : "#536173",
        strokeWidth: Math.min(3, 1 + edge.weight),
      },
    })),
  };
}

function PanelLabel({ icon, label }: { icon: ReactNode; label: string }) {
  return (
    <div className="flex items-center gap-2 text-xs uppercase tracking-[0.16em] text-slate-500">
      {icon}
      {label}
    </div>
  );
}

function DiagnosticsPanel({ errors }: { errors: ParseError[] }) {
  const visibleErrors = errors.slice(0, 6);

  return (
    <div className="mt-2 rounded border border-white/10 bg-[#080b10]">
      <div className="flex items-center justify-between border-b border-white/10 px-3 py-2">
        <span className="text-xs uppercase tracking-[0.16em] text-slate-500">Diagnostics</span>
        <span
          className={[
            "rounded border px-2 py-0.5 text-[10px] uppercase tracking-[0.14em]",
            errors.length
              ? "border-rose-300/30 bg-rose-300/10 text-rose-100"
              : "border-emerald-300/20 bg-emerald-300/10 text-emerald-100",
          ].join(" ")}
        >
          {errors.length ? `${errors.length} issue${errors.length === 1 ? "" : "s"}` : "clean"}
        </span>
      </div>
      {errors.length ? (
        <div className="max-h-32 overflow-auto">
          {visibleErrors.map((error, index) => (
            <div
              key={`${error.line ?? "grammar"}-${index}`}
              className="grid grid-cols-[64px_1fr] gap-2 border-b border-white/[0.06] px-3 py-2 text-xs last:border-b-0"
            >
              <span className="font-mono text-rose-200">{error.line ? `L${error.line}` : "GRAM"}</span>
              <span className="text-slate-300">{error.message}</span>
            </div>
          ))}
          {errors.length > visibleErrors.length ? (
            <div className="px-3 py-2 text-xs text-slate-500">
              +{errors.length - visibleErrors.length} more diagnostics
            </div>
          ) : null}
        </div>
      ) : (
        <div className="px-3 py-2 text-xs text-slate-500">No compiler diagnostics.</div>
      )}
    </div>
  );
}

function ActionButton({
  disabled,
  label,
  onClick,
}: {
  disabled: boolean;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      className="rounded border border-cyan-300/25 bg-cyan-300/10 px-3 py-2 text-sm text-cyan-50 transition hover:border-cyan-300/50 disabled:cursor-not-allowed disabled:opacity-40"
      disabled={disabled}
      type="button"
      onClick={onClick}
    >
      {label}
    </button>
  );
}

function HudStat({
  label,
  value,
  tone,
}: {
  label: string;
  value: string | number;
  tone: "good" | "bad" | "neutral";
}) {
  const color = tone === "good" ? "text-emerald-200" : tone === "bad" ? "text-rose-200" : "text-slate-100";
  return (
    <div className="rounded border border-white/10 bg-black/25 p-2">
      <div className="text-[10px] uppercase tracking-[0.14em] text-slate-500">{label}</div>
      <div className={`mt-1 text-sm font-semibold ${color}`}>{value}</div>
    </div>
  );
}

function StatusPill({
  status,
  apiState,
}: {
  status: PrefixStatus | null;
  apiState: "connecting" | "ready" | "offline";
}) {
  if (apiState !== "ready") {
    return (
      <span className="rounded border border-amber-300/30 bg-amber-300/10 px-2 py-1 text-xs text-amber-100">
        API {apiState}
      </span>
    );
  }
  return (
    <span
      className={[
        "rounded border px-2 py-1 text-xs uppercase tracking-[0.14em]",
        status?.reachable
          ? "border-emerald-300/30 bg-emerald-300/10 text-emerald-100"
          : "border-rose-300/30 bg-rose-300/10 text-rose-100",
      ].join(" ")}
    >
      {status?.reachable ? "reachable" : "dead end"}
    </span>
  );
}

function TokenChip({ token }: { token: string }) {
  return (
    <span className="rounded border border-cyan-300/20 bg-cyan-300/10 px-2 py-1 font-mono text-xs text-cyan-50">
      {JSON.stringify(token)}
    </span>
  );
}

function explainStatus(status: PrefixStatus | null, specName: string) {
  if (!status) {
    return "The grammar has not produced a valid analysis result yet.";
  }

  if (!status.prefix) {
    if (status.reachable) {
      return `You have not typed a prefix yet. This ${specName} grammar can still produce a valid output.`;
    }
    return "The empty prefix cannot be completed under the current grammar.";
  }

  if (status.complete) {
    return "This prefix is already a complete valid output, and it may also allow longer continuations if the grammar permits them.";
  }

  if (status.reachable) {
    return "This prefix is not complete yet, but at least one valid completion remains reachable.";
  }

  return "This prefix is a dead end: no valid completion remains reachable under the current grammar.";
}

function nodeTooltip(node: { label: string; examples?: string[] }) {
  if (!node.examples?.length) {
    return `${node.label}\nNo short example found in the analysis budget.`;
  }
  return `${node.label}\nCan produce:\n${node.examples.join("\n")}`;
}

function OfflinePanel() {
  return (
    <div className="grid h-full place-items-center p-8">
      <div className="max-w-md rounded border border-amber-300/20 bg-amber-300/10 p-4 text-sm text-amber-100">
        Start the FastAPI service on port 8000 to load the workbench scene.
      </div>
    </div>
  );
}

function toggleClass(active: boolean) {
  return [
    "rounded border px-3 py-2 text-sm transition",
    active
      ? "border-cyan-300/40 bg-cyan-300/10 text-cyan-50"
      : "border-white/10 bg-black/20 text-slate-400 hover:border-white/20",
  ].join(" ");
}

function percent(value: number) {
  return `${Math.round(value * 100)}%`;
}

function buildGrammarCompletions(source: string) {
  const nonterminals = Array.from(source.matchAll(/<([^>\s]+)>/g))
    .map((match) => match[1])
    .filter((value, index, values) => values.indexOf(value) === index)
    .sort();

  return (context: CompletionContext) => {
    const before = context.matchBefore(/[<\w:=>|-]*/);
    if (!before || (before.from === before.to && !context.explicit)) {
      return null;
    }

    return {
      from: before.from,
      options: [
        {
          label: "<rule> ::= ",
          type: "keyword",
          apply: "<rule> ::= ",
          detail: "production",
        },
        {
          label: "::=",
          type: "operator",
          apply: "::= ",
          detail: "production separator",
        },
        {
          label: "ε",
          type: "constant",
          apply: "ε",
          detail: "epsilon",
        },
        {
          label: "|",
          type: "operator",
          apply: "| ",
          detail: "alternative",
        },
        ...nonterminals.map((name) => ({
          label: `<${name}>`,
          type: "variable",
          apply: `<${name}>`,
          detail: "nonterminal",
        })),
      ],
    };
  };
}

function diagnosticsForEditor(source: string, errors: ParseError[]): Diagnostic[] {
  const lines = source.split(/\r?\n/);

  return errors.map((error) => {
    const lineNumber = error.line ?? 1;
    const lineOffset = lines.slice(0, Math.max(0, lineNumber - 1)).reduce(
      (total, line) => total + line.length + 1,
      0,
    );
    const lineLength = lines[Math.max(0, lineNumber - 1)]?.length ?? 1;

    return {
      from: lineOffset,
      to: Math.max(lineOffset + 1, lineOffset + lineLength),
      severity: "error",
      message: error.message,
    };
  });
}

const grammarEditorTheme = EditorView.theme(
  {
    "&": {
      backgroundColor: "#080b10",
      color: "#d7e0ea",
      fontSize: "12px",
    },
    ".cm-content": {
      fontFamily: "var(--font-mono)",
      caretColor: "#67e8f9",
      padding: "12px 0",
    },
    ".cm-line": {
      padding: "0 12px",
    },
    ".cm-gutters": {
      backgroundColor: "#090d13",
      borderRight: "1px solid rgba(255,255,255,0.08)",
      color: "#526174",
    },
    ".cm-activeLine": {
      backgroundColor: "rgba(103, 232, 249, 0.07)",
    },
    ".cm-activeLineGutter": {
      backgroundColor: "rgba(103, 232, 249, 0.08)",
      color: "#bae6fd",
    },
    ".cm-selectionBackground": {
      backgroundColor: "rgba(103, 232, 249, 0.22) !important",
    },
    ".cm-tooltip": {
      backgroundColor: "#0d131c",
      border: "1px solid rgba(255,255,255,0.12)",
      color: "#d7e0ea",
    },
    ".cm-tooltip-autocomplete ul li[aria-selected]": {
      backgroundColor: "rgba(103, 232, 249, 0.16)",
      color: "#ecfeff",
    },
    ".cm-diagnostic": {
      borderLeft: "3px solid #fb7185",
      backgroundColor: "rgba(251, 113, 133, 0.10)",
    },
    ".cm-lintRange-error": {
      backgroundImage:
        "linear-gradient(45deg, transparent 65%, #fb7185 80%, transparent 90%)",
      backgroundPosition: "left bottom",
      backgroundRepeat: "repeat-x",
      backgroundSize: "8px 3px",
    },
  },
  { dark: true },
);
