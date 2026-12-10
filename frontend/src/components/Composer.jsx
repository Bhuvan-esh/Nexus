import React, { useState, useRef, useEffect } from "react";
import { AlertTriangle, Paperclip, FileText, X } from "lucide-react";
import { Orb } from "./Orb";

const MAX_CHAR_LIMIT = 500;

export function Composer({ onSend, isProcessing, completedStages = 0 }) {
  const [text, setText] = useState("");
  const [attachedPdf, setAttachedPdf] = useState(null);
  const [error, setError] = useState(null);
  const [isResolved, setIsResolved] = useState(false);
  const prevProcessingRef = useRef(isProcessing);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);

  // Auto-resize textarea up to ~5 lines
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 130)}px`;
    }
  }, [text]);

  // Track processing completion to trigger momentary 'resolved' state (§3.B)
  useEffect(() => {
    if (prevProcessingRef.current && !isProcessing) {
      setIsResolved(true);
      const timer = setTimeout(() => {
        setIsResolved(false);
      }, 1400);
      return () => clearTimeout(timer);
    }
    prevProcessingRef.current = isProcessing;
  }, [isProcessing]);

  const handleChange = (e) => {
    const val = e.target.value;
    setText(val);

    if (!val.trim()) {
      setError(null);
      return;
    }

    // Reject non-Latin characters (Devanagari, Kannada, Kanji, Arabic, etc.)
    const nonLatinRegex = /[^\u0000-\u007F\u00A0-\u00FF]/;
    if (nonLatinRegex.test(val)) {
      setError("NEXUS accepts English text in Latin script only.");
      return;
    }

    if (val.length > MAX_CHAR_LIMIT) {
      setError(`Input exceeds the maximum limit of ${MAX_CHAR_LIMIT} characters.`);
      return;
    }

    setError(null);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setError("Only PDF files (.pdf) can be attached.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setError("PDF file exceeds the 20 MB limit.");
      return;
    }
    setError(null);
    setAttachedPdf(file);
    e.target.value = "";
    setTimeout(() => textareaRef.current?.focus(), 0);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
        setError("Only PDF files (.pdf) can be attached.");
        return;
      }
      setError(null);
      setAttachedPdf(file);
      setTimeout(() => textareaRef.current?.focus(), 0);
    }
  };

  const handleSubmit = () => {
    const trimmed = text.trim();
    if ((!trimmed && !attachedPdf) || isProcessing || error) return;
    onSend(trimmed, attachedPdf);
    setText("");
    setAttachedPdf(null);
    setError(null);
  };

  let orbState = "idle";
  if (isProcessing) {
    orbState = "thinking";
  } else if (isResolved) {
    orbState = "resolved";
  } else if (text.trim().length > 0 || attachedPdf) {
    orbState = "typing";
  }

  const charCount = text.length;
  const isNearLimit = charCount > MAX_CHAR_LIMIT * 0.85;

  return (
    <div className="w-full max-w-3xl mx-auto px-4 pb-6 pt-2">
      {/* Inline Validation Alert in 'attention' amber with glyph */}
      {error && (
        <div
          role="alert"
          className="mb-2 flex items-center gap-2 px-3 py-2 rounded-input bg-attention/10 border border-attention/30 text-ink text-xs font-medium animate-fade-in"
        >
          <AlertTriangle className="w-3.5 h-3.5 text-attention flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Composer Box */}
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
        className="relative bg-card rounded-card border border-ink/8 p-2 pl-3 shadow-card focus-within:border-accent/40 focus-within:shadow-md transition-all"
      >
        {/* Attached PDF Chip (LLM-style) */}
        {attachedPdf && (
          <div className="mb-2 mx-1 flex items-center justify-between gap-2 px-3 py-1.5 rounded-lg bg-protected/10 border border-protected/25 text-xs animate-fade-in">
            <div className="flex items-center gap-2 min-w-0">
              <FileText className="w-3.5 h-3.5 text-protected flex-shrink-0" />
              <span className="font-mono text-[11px] font-semibold text-ink truncate max-w-[200px]">
                {attachedPdf.name}
              </span>
              <span className="text-[10px] font-mono text-ink/50 flex-shrink-0">
                {(attachedPdf.size / 1024).toFixed(1)} KB
              </span>
              <span className="text-[10px] font-mono text-protected font-semibold hidden sm:inline">
                · Ready (press Enter to upload)
              </span>
            </div>
            <button
              type="button"
              onClick={() => setAttachedPdf(null)}
              aria-label="Remove attached PDF"
              className="p-0.5 rounded hover:bg-ink/8 text-ink/50 hover:text-ink transition-colors flex-shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div className="flex items-end gap-2">
          {/* Attach PDF button */}
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            onChange={handleFileChange}
            className="hidden"
          />
          <button
            type="button"
            disabled={isProcessing}
            onClick={() => fileInputRef.current?.click()}
            title="Attach PDF document"
            aria-label="Attach PDF document"
            className="p-2 mb-0.5 rounded-full text-ink/55 hover:text-ink hover:bg-ink/6 disabled:opacity-40 transition-colors flex-shrink-0"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <textarea
            ref={textareaRef}
            value={text}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            placeholder={
              attachedPdf
                ? "Press Enter to transliterate attached PDF..."
                : "Type English text or attach a PDF to transliterate..."
            }
            rows={1}
            disabled={isProcessing}
            className="flex-1 bg-transparent border-0 resize-none py-2 text-[15px] leading-relaxed text-ink placeholder:text-ink/40 focus:outline-none focus:ring-0 max-h-32"
          />

          <div className="flex items-center gap-2 pb-0.5">
            {/* Character counter (0/500) */}
            <span
              className={`text-[11px] font-mono tracking-tight transition-colors ${
                charCount > MAX_CHAR_LIMIT
                  ? "text-accent font-semibold"
                  : isNearLimit
                  ? "text-attention font-medium"
                  : "text-ink/40"
              }`}
            >
              {charCount}/{MAX_CHAR_LIMIT}
            </span>

            {/* Primary 72px Orb */}
            <Orb
              state={orbState}
              completedStages={completedStages}
              onClick={handleSubmit}
              disabled={isProcessing || (!text.trim() && !attachedPdf) || !!error}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
