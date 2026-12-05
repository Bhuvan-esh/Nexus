import React, { useState } from "react";
import { Sliders, RefreshCw } from "lucide-react";

export function Lab() {
  const [tau, setTau] = useState(0.70);
  const [testWord, setTestWord] = useState("Hello");

  // Confidence threshold tau only — other ranking parameters
  // (alpha, beta, gamma) are not connected to the backend
  // and cannot affect transliteration results.
  const handleTauChange = (val) => {
    setTau(parseFloat(val));
  };

  return (
    <div className="flex-1 overflow-y-auto p-6 sm:p-10 max-w-3xl mx-auto animate-fade-in">
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-1">
          <Sliders className="w-5 h-5 text-accent" />
          <h2 className="font-serif text-2xl font-semibold text-ink">
            Parameter Tuning Lab
          </h2>
        </div>
        <p className="text-sm text-ink/70">
          Ranking parameter tuning is not currently connected to the backend.
          Candidate selection uses fixed weights (α=0.5, β=0.5, γ=0.0)
          as configured in the backend pipeline.
        </p>
      </div>

      <div className="bg-card rounded-card border border-ink/8 p-6 shadow-card space-y-4">
        {/* Mathematical formulation banner */}
        <div className="p-3 bg-code rounded-lg font-mono text-xs text-ink/80 border border-ink/8">
          Score(k | w, ctx) = α·P(k, w) + β·L(k, w) + γ·X(k, ctx)
          <span className="block mt-1 text-[11px] text-ink/50">
            Constraint: α + β = 1.0 (when γ = 0 for context-free baseline)
            <br />
            <span className="text-ink/50 block">
              (Tuning parameters are not adjustable via this interface; values
              are set by the backend pipeline.)
            </span>
          </span>
        </div>

        {/* tau Slider */}
        <div className="space-y-2 pt-2 border-t border-ink/8">
          <div className="flex justify-between text-xs font-mono">
            <span>Confidence Threshold (τ):</span>
            <span className="text-attention font-bold">{tau.toFixed(2)}</span>
          </div>
          <input
            type="range"
            min="0.4"
            max="0.95"
            step="0.05"
            value={tau}
            onChange={(e) => setTau(parseFloat(e.target.value))}
            className="w-full accent-attention cursor-pointer"
          />
          <p className="text-[11px] text-ink/50">
            Tokens scoring below τ trigger the fail-closed amber warning flag.
          </p>
        </div>
      </div>
    </div>
  );
}