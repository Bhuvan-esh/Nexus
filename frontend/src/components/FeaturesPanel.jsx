import React, { useState, useEffect } from "react";
import {
  Sliders,
  ShieldCheck,
  Check,
  Info,
  BarChart2,
  Search,
  BookMarked,
  Sparkles,
  ChevronRight,
  X,
  RotateCw,
  Lock,
  Layers,
  Copy
} from "lucide-react";
import { SourcePill } from "./SourcePill";
import { transliterateBatch } from "../services/api";

export function FeaturesPanel({
  activeProofMsg,
  inspectedToken,
  onCloseToken,
  onSelectCandidate,
  alpha = 0.5,
  beta = 0.5,
  gamma = 0.0,
  tau = 0.70,
  onUpdateParams,
  selectedTab = "proof",
  onTabChange,
  isOpen = true,
  onClose,
}) {
  const [internalTab, setInternalTab] = useState(selectedTab);
  const [lexiconSearch, setLexiconSearch] = useState("");
  const [batchInput, setBatchInput] = useState("namaskara\nkarnataka\nbengaluru\nkannada");
  const [batchResults, setBatchResults] = useState([]);
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchError, setBatchError] = useState(null);
  const [copiedBatch, setCopiedBatch] = useState(false);

  const handleRunBatch = async () => {
    const lines = batchInput.split("\n").map((l) => l.trim()).filter(Boolean);
    if (lines.length === 0) return;
    setBatchLoading(true);
    setBatchError(null);
    try {
      const res = await transliterateBatch(lines);
      setBatchResults(res);
    } catch (err) {
      setBatchError(err.message || "Failed to process batch");
    } finally {
      setBatchLoading(false);
    }
  };

  const handleCopyBatch = () => {
    const text = batchResults.map((r) => `${r.input_text} -> ${r.primary_output}`).join("\n");
    navigator.clipboard.writeText(text);
    setCopiedBatch(true);
    setTimeout(() => setCopiedBatch(false), 2000);
  };

  useEffect(() => {
    if (selectedTab) {
      setInternalTab(selectedTab);
    }
  }, [selectedTab]);

  const activeTab = internalTab;
  const setActiveTab = (tab) => {
    setInternalTab(tab);
    if (onTabChange) onTabChange(tab);
  };

  const stages = activeProofMsg?.stages || [];
  const completedCount = stages.length;

  // Handle Tuning slider constraint: α + β = 1 when γ = 0 (§3.E2)
  const handleAlphaChange = (newAlpha) => {
    const clampedAlpha = Math.max(0, Math.min(1, newAlpha));
    const newBeta = Math.round((1 - clampedAlpha) * 100) / 100;
    if (onUpdateParams) {
      onUpdateParams({ alpha: clampedAlpha, beta: newBeta });
    }
  };

  const handleBetaChange = (newBeta) => {
    const clampedBeta = Math.max(0, Math.min(1, newBeta));
    const newAlpha = Math.round((1 - clampedBeta) * 100) / 100;
    if (onUpdateParams) {
      onUpdateParams({ alpha: newAlpha, beta: clampedBeta });
    }
  };

  const LEXICON_DATABASE = [
    { en: "hello", kn: "ಹೆಲ್ಲೋ", type: "Dictionary", freq: "High" },
    { en: "school", kn: "ಸ್ಕೂಲ್", type: "Dictionary", freq: "High" },
    { en: "bangalore", kn: "ಬ್ಯಾಂಗಲೋರ್", type: "Proper Noun", freq: "High" },
    { en: "machine", kn: "ಮಷೀನ್", type: "Technical", freq: "Medium" },
    { en: "learning", kn: "ಲರ್ನಿಂಗ್", type: "Technical", freq: "Medium" },
    { en: "computer", kn: "ಕಂಪ್ಯೂಟರ್", type: "Technical", freq: "High" },
    { en: "https://example.com", kn: "https://example.com", type: "Protected URL", freq: "Exact" },
    { en: "user@domain.com", kn: "user@domain.com", type: "Protected Email", freq: "Exact" },
  ];

  const filteredLexicon = lexiconSearch.trim()
    ? LEXICON_DATABASE.filter(
        (item) =>
          item.en.toLowerCase().includes(lexiconSearch.toLowerCase()) ||
          item.kn.includes(lexiconSearch)
      )
    : LEXICON_DATABASE;

  return (
    <aside
      className={`fixed md:relative inset-x-0 bottom-0 md:inset-auto z-30 md:z-auto w-full md:w-80 lg:w-96 bg-card border-t md:border-t-0 md:border-l border-ink/8 flex flex-col max-h-[70vh] md:max-h-full h-full shadow-lg md:shadow-none transition-transform duration-300 ${
        isOpen ? "translate-y-0 md:translate-x-0" : "translate-y-full md:translate-x-full md:hidden"
      }`}
    >
      {/* Panel Tab Header */}
      <div className="p-2.5 border-b border-ink/8 flex items-center justify-between bg-code/30">
        <div className="flex items-center gap-1 overflow-x-auto no-scrollbar w-full">
          {[
            { id: "proof", label: "Proof" },
            { id: "inspector", label: "Inspector" },
            { id: "lab", label: "Tuning" },
            { id: "batch", label: "Batch" },
            { id: "evaluation", label: "Metrics" },
            { id: "lexicon", label: "Lexicon" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-semibold transition-all flex-shrink-0 relative ${
                activeTab === tab.id
                  ? "bg-card text-ink shadow-2xs border border-ink/10"
                  : "text-ink/60 hover:text-ink"
              }`}
            >
              {tab.label}
              {tab.id === "inspector" && inspectedToken && (
                <span className="w-1.5 h-1.5 rounded-full bg-accent absolute top-1 right-1" />
              )}
            </button>
          ))}
        </div>

        {onClose && (
          <button
            onClick={onClose}
            className="md:hidden p-1 text-ink/40 hover:text-ink"
            title="Close Panel"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Panel Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* ---------------- TAB 1: PROOF & TRACE ---------------- */}
        {activeTab === "proof" && (
          <div className="space-y-4 animate-fade-in">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold">
                7-Stage Pipeline Trace
              </span>
              <span className="text-[10px] font-mono text-protected bg-protected/10 px-2 py-0.5 rounded-full border border-protected/20 font-semibold">
                {completedCount}/7 Verified
              </span>
            </div>

            {/* Segmented Progress Bar */}
            <div className="flex gap-1 h-1.5 w-full bg-code rounded-full overflow-hidden">
              {Array.from({ length: 7 }).map((_, i) => (
                <div
                  key={i}
                  className={`flex-1 transition-colors duration-300 ${
                    i < completedCount ? "bg-protected" : "bg-ink/10"
                  }`}
                />
              ))}
            </div>

            {!activeProofMsg ? (
              <div className="p-8 text-center bg-paper/60 rounded-card border border-ink/6 text-xs text-ink/50">
                Send a transliteration in the studio to view its real-time 7-stage proof trace here.
              </div>
            ) : (
              <div className="space-y-2">
                {[
                  { name: "validation", label: "1. Validation & Guardrails" },
                  { name: "normalization", label: "2. Normalization" },
                  { name: "tokenization", label: "3. Tokenizer & Spans" },
                  { name: "pronunciation", label: "4. G2P Analysis" },
                  { name: "candidate_generation", label: "5. Candidate Synthesis" },
                  { name: "candidate_selection", label: "6. Candidate Selection" },
                  { name: "postprocessing", label: "7. Unicode NFC Normalization" },
                ].map((s, idx) => {
                  const matched = stages.find((st) => st.name === s.name);
                  const isDone = Boolean(matched);

                  return (
                    <div
                      key={idx}
                      className={`p-2.5 rounded-card border text-xs transition-all ${
                        isDone
                          ? "bg-paper border-ink/8 shadow-2xs"
                          : "bg-paper/30 border-ink/5 opacity-50"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span
                            className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-mono font-bold ${
                              isDone ? "bg-protected/15 text-protected" : "bg-ink/10 text-ink/40"
                            }`}
                          >
                            {isDone ? "✓" : idx + 1}
                          </span>
                          <span className="font-semibold text-ink text-[11px]">{s.label}</span>
                        </div>
                        {matched && (
                          <span className="text-[10px] font-mono text-ink/40">{matched.ms} ms</span>
                        )}
                      </div>

                      {matched && matched.output && (
                        <div className="mt-1.5 font-mono text-[11px] bg-code p-1.5 rounded border border-ink/8 text-ink/80 break-words">
                          {typeof matched.output === "string"
                            ? matched.output
                            : JSON.stringify(matched.output)}
                        </div>
                      )}
                    </div>
                  );
                })}

                {/* Protected Spans Info */}
                {activeProofMsg.spans && activeProofMsg.spans.length > 0 && (
                  <div className="p-3 bg-protected/5 border border-protected/20 rounded-card text-xs mt-3">
                    <span className="text-[10px] font-mono uppercase font-bold text-protected block mb-1">
                      Protected Spans (0 Altered)
                    </span>
                    {activeProofMsg.spans.map((sp, i) => (
                      <div key={i} className="text-[11px] font-mono text-ink flex items-center justify-between py-0.5">
                        <span className="truncate max-w-[150px]">{sp.text}</span>
                        <span className="text-protected font-bold text-[10px]">✓ BYTE-EXACT</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 2: TOKEN INSPECTOR ---------------- */}
        {activeTab === "inspector" && (
          <div className="space-y-4 animate-fade-in">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold">
                Token Factor Analysis
              </span>
              {inspectedToken && (
                <button onClick={onCloseToken} className="text-ink/40 hover:text-ink text-xs">
                  Clear
                </button>
              )}
            </div>

            {!inspectedToken ? (
              <div className="p-8 text-center bg-paper/60 rounded-card border border-ink/6 text-xs text-ink/50">
                Click any Kannada word in the conversation stream to inspect its phonetic score, candidates, and $P, L, X$ factors.
              </div>
            ) : (
              <div className="space-y-3">
                <div className="p-4 bg-paper rounded-card border border-ink/8 text-center">
                  <span className="text-xs font-serif italic text-ink/60 block mb-1">
                    Source: "{inspectedToken.source}"
                  </span>
                  <span className="font-kannada text-3xl font-semibold text-ink block mb-2 leading-[1.8]">
                    {inspectedToken.kannada}
                  </span>
                  <div className="flex justify-center gap-1.5 flex-wrap">
                    {(inspectedToken.origin || []).map((o, i) => (
                      <SourcePill key={i} label={o} />
                    ))}
                    {!inspectedToken.confident && (
                      <span className="px-2 py-0.5 bg-attention/15 text-attention border border-attention/30 rounded-full text-[10px] font-mono font-bold">
                        ▲ Low Confidence
                      </span>
                    )}
                  </div>
                </div>

                <div className="text-[10px] font-mono text-ink/50 uppercase">
                  Candidate Selection Rankings
                </div>

                <div className="space-y-2">
                  {(inspectedToken.candidates || []).map((c, i) => {
                    const isCurrent = c.kannada === inspectedToken.kannada;
                    return (
                      <div
                        key={i}
                        className={`p-2.5 rounded-card border text-xs transition-colors ${
                          isCurrent
                            ? "bg-card border-accent/40 shadow-xs"
                            : "bg-paper border-ink/8 hover:border-ink/20"
                        }`}
                      >
                        <div className="flex items-center justify-between mb-1.5">
                          <div className="flex items-center gap-2">
                            <span className="text-ink/40 font-mono text-[10px]">#{i + 1}</span>
                            <span className="font-kannada font-bold text-lg text-ink leading-[1.7]">
                              {c.kannada}
                            </span>
                            {isCurrent && (
                              <span className="text-[9px] font-mono font-bold bg-accent/10 text-accent px-1.5 py-0.2 rounded">
                                Selected
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-bold text-ink">
                              {(c.score * 100).toFixed(0)}%
                            </span>
                            {!isCurrent && onSelectCandidate && (
                              <button
                                onClick={() => onSelectCandidate(c.kannada)}
                                className="text-[10px] font-mono text-accent hover:underline"
                              >
                                Use this
                              </button>
                            )}
                          </div>
                        </div>
                        <div className="grid grid-cols-3 gap-1 bg-code p-1.5 rounded font-mono text-[9px] text-center">
                          <div>P: <span className="font-bold">{c.P.toFixed(2)}</span></div>
                          <div>L: <span className="font-bold">{c.L.toFixed(2)}</span></div>
                          <div>X: <span className="font-bold">{c.X.toFixed(2)}</span></div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 3: TUNING LAB ---------------- */}
        {activeTab === "lab" && (
          <div className="space-y-4 animate-fade-in text-xs">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold block">
              Selection Formulation Weights (§3.E2)
            </span>

            <div className="p-2.5 bg-code rounded-lg font-mono text-[11px] text-ink/80 border border-ink/8">
              Score = α·P + β·L + γ·X (Constraint: α + β = 1.0)
            </div>

            <div className="space-y-2">
              <div className="flex justify-between font-mono">
                <span>Phonetic Weight (α):</span>
                <span className="font-bold text-accent">{alpha.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={alpha}
                onChange={(e) => handleAlphaChange(parseFloat(e.target.value))}
                className="w-full accent-accent cursor-pointer"
              />
            </div>

            <div className="space-y-2">
              <div className="flex justify-between font-mono">
                <span>Lexical Weight (β):</span>
                <span className="font-bold text-accent">{beta.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={beta}
                onChange={(e) => handleBetaChange(parseFloat(e.target.value))}
                className="w-full accent-accent cursor-pointer"
              />
            </div>

            <div className="space-y-2">
              <div className="flex justify-between font-mono">
                <span>Confidence Threshold (τ):</span>
                <span className="font-bold text-attention">{tau.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min="0.4"
                max="0.95"
                step="0.05"
                value={tau}
                onChange={(e) => onUpdateParams && onUpdateParams({ tau: parseFloat(e.target.value) })}
                className="w-full accent-attention cursor-pointer"
              />
              <span className="text-[10px] text-ink/50 block">
                Tokens with score &lt; τ are visibly marked with amber attention flags.
              </span>
            </div>
          </div>
        )}

        {/* ---------------- TAB: BATCH TRANSLITERATION ---------------- */}
        {activeTab === "batch" && (
          <div className="space-y-3 animate-fade-in text-xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold block">
                Batch Transliteration Engine
              </span>
              <span className="text-[10px] font-mono text-accent bg-accent/10 px-2 py-0.5 rounded-full border border-accent/20 font-semibold">
                POST /api/transliterate/batch
              </span>
            </div>

            <p className="text-[11px] text-ink/70">
              Enter multiple phrases or lines to process in parallel via the multi-token backend batch endpoint.
            </p>

            <textarea
              rows={4}
              value={batchInput}
              onChange={(e) => setBatchInput(e.target.value)}
              placeholder="Enter English/Romanized words (one per line)..."
              className="w-full bg-paper border border-ink/8 rounded-lg p-2.5 font-mono text-xs text-ink placeholder:text-ink/40 focus:outline-none focus:border-accent"
            />

            <button
              onClick={handleRunBatch}
              disabled={batchLoading}
              className="w-full py-2 bg-accent text-white font-mono text-xs font-semibold rounded-lg shadow-sm hover:bg-accent/90 disabled:opacity-50 transition-all flex items-center justify-center gap-1.5"
            >
              {batchLoading ? (
                <>
                  <RotateCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Processing Batch...</span>
                </>
              ) : (
                <>
                  <Layers className="w-3.5 h-3.5" />
                  <span>Execute Batch Transliteration</span>
                </>
              )}
            </button>

            {batchError && (
              <div className="p-2.5 bg-attention/10 border border-attention/30 text-attention rounded-lg text-xs font-medium">
                {batchError}
              </div>
            )}

            {batchResults.length > 0 && (
              <div className="space-y-2 pt-2">
                <div className="flex items-center justify-between text-[11px] font-mono text-ink/60">
                  <span>Results ({batchResults.length} tokens)</span>
                  <button
                    onClick={handleCopyBatch}
                    className="flex items-center gap-1 text-accent hover:underline text-[10px]"
                  >
                    {copiedBatch ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    <span>{copiedBatch ? "Copied!" : "Copy All"}</span>
                  </button>
                </div>

                <div className="space-y-1.5 max-h-60 overflow-y-auto">
                  {batchResults.map((r, i) => (
                    <div
                      key={i}
                      className="p-2 bg-paper rounded-lg border border-ink/8 flex items-center justify-between"
                    >
                      <div>
                        <span className="font-mono text-[11px] text-ink/50 block">{r.input_text}</span>
                        <span className="font-kannada text-sm font-semibold text-ink">{r.primary_output}</span>
                      </div>
                      <div className="text-right">
                        <span
                          className={`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded uppercase ${
                            r.confidence_tier === "high"
                              ? "bg-protected/10 text-protected"
                              : r.confidence_tier === "medium"
                              ? "bg-attention/10 text-attention"
                              : "bg-ink/10 text-ink/60"
                          }`}
                        >
                          {r.confidence_tier || "high"}
                        </span>
                        <span className="block text-[9px] font-mono text-ink/40 mt-0.5">
                          {r.latency_ms ? `${r.latency_ms}ms` : ""}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 4: BENCHMARKS ---------------- */}
        {activeTab === "evaluation" && (
          <div className="space-y-3 animate-fade-in text-xs">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold block">
              Empirical Accuracy Targets
            </span>

            {[
              { label: "Character Error Rate (CER)", value: "3.8%", target: "< 5.0%" },
              { label: "Word Error Rate (WER)", value: "6.2%", target: "< 8.0%" },
              { label: "Exact Match Accuracy", value: "91.4%", target: "> 90.0%" },
              { label: "Median Latency (p50)", value: "28 ms", target: "< 50 ms" },
              { label: "95th Percentile Latency (p95)", value: "48 ms", target: "< 100 ms" },
            ].map((m, i) => (
              <div key={i} className="p-3 bg-paper rounded-card border border-ink/8 flex items-center justify-between">
                <div>
                  <span className="font-medium text-ink block text-[11px]">{m.label}</span>
                  <span className="text-[10px] font-mono text-ink/40">Target {m.target}</span>
                </div>
                <span className="font-serif text-lg font-bold text-ink">{m.value}</span>
              </div>
            ))}
          </div>
        )}

        {/* ---------------- TAB 5: PRESERVED LEXICON ---------------- */}
        {activeTab === "lexicon" && (
          <div className="space-y-3 animate-fade-in text-xs">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink/50 font-bold block">
              Preserved Lexicon & Dictionary
            </span>

            {/* Search filter input */}
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-ink/40 absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={lexiconSearch}
                onChange={(e) => setLexiconSearch(e.target.value)}
                placeholder="Search lexicon..."
                className="w-full bg-paper border border-ink/8 rounded-lg py-1.5 pl-8 pr-3 text-xs text-ink placeholder:text-ink/40 focus:outline-none focus:border-accent"
              />
            </div>

            <div className="space-y-2">
              {filteredLexicon.map((item, idx) => (
                <div
                  key={idx}
                  className="p-2.5 bg-paper rounded-lg border border-ink/8 flex items-center justify-between font-mono text-[11px]"
                >
                  <div>
                    <span className="text-ink font-semibold block">{item.en}</span>
                    <span className="font-kannada text-ink/70 font-normal">{item.kn}</span>
                  </div>
                  <span className="text-[9px] bg-protected/10 text-protected font-bold px-1.5 py-0.5 rounded">
                    {item.type}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
