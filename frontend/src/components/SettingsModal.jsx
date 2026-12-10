import React, { useState } from "react";
import {
  X,
  User,
  Database,
  Check,
  AlertTriangle,
  Sliders,
  Eye,
  Type
} from "lucide-react";

export function SettingsModal({
  isOpen,
  onClose,
  currentUser,
  onUpdateUser,
  displayPreferences = {
    showPipeline: true,
    showConfidenceFlags: true,
    showInterlinear: true,
    kannadaTextSize: "normal",
  },
  onUpdateDisplayPreferences,
}) {
  const [username, setUsername] = useState(currentUser?.username || "NEXUS");
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  if (!isOpen) return null;

  const handleSaveProfile = (e) => {
    e.preventDefault();
    const trimmed = username.trim();
    if (!trimmed) {
      setError("Display name cannot be empty.");
      return;
    }

    if (trimmed === currentUser?.username) {
      setSuccess("Display name unchanged.");
      return;
    }

    setError(null);
    if (onUpdateUser) {
      onUpdateUser({ ...currentUser, username: trimmed });
    }
    setSuccess("Display name updated!");
  };

  const togglePref = (key) => {
    if (onUpdateDisplayPreferences) {
      onUpdateDisplayPreferences({
        ...displayPreferences,
        [key]: !displayPreferences[key],
      });
    }
  };

  const setKannadaSize = (size) => {
    if (onUpdateDisplayPreferences) {
      onUpdateDisplayPreferences({
        ...displayPreferences,
        kannadaTextSize: size,
      });
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/40 backdrop-blur-xs animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-card border border-ink/10 rounded-2xl p-6 sm:p-7 max-w-lg w-full shadow-2xl relative space-y-6 max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-ink/8 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-accent/15 text-accent flex items-center justify-center font-bold text-sm">
              ⚙
            </div>
            <div>
              <h3 className="font-serif text-lg font-semibold text-ink">
                Settings & Preferences
              </h3>
              <p className="text-[11px] text-ink/50">
                Manage your NEXUS display name and interface preferences
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-ink/40 hover:text-ink hover:bg-paper transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Alerts */}
        {error && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-attention/10 border border-attention/30 text-xs text-ink font-medium">
            <AlertTriangle className="w-4 h-4 text-attention flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-protected/10 border border-protected/30 text-xs text-ink font-medium">
            <Check className="w-4 h-4 text-protected flex-shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {/* 1. Profile Section */}
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="flex items-center gap-4 p-3 bg-paper rounded-xl border border-ink/8">
            <div className="w-12 h-12 rounded-full bg-accent text-card font-serif font-bold text-xl flex items-center justify-center shadow-xs">
              {currentUser?.username?.[0]?.toUpperCase() || "N"}
            </div>
            <div className="flex-1 min-w-0">
              <span className="text-xs font-semibold text-ink block truncate">
                {currentUser?.username || "NEXUS"}
              </span>
              <span className="text-[11px] text-ink/50 font-mono block truncate">
                Local Workspace
              </span>
            </div>
          </div>

          <div className="space-y-3">
            <div>
              <label className="block text-[11px] font-semibold text-ink/70 uppercase tracking-wider mb-1">
                Display Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-ink/40 absolute left-3 top-3" />
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-paper border border-ink/10 rounded-input py-2 pl-9 pr-3 text-xs text-ink focus:outline-none focus:border-accent"
                />
              </div>
            </div>
          </div>

          <div className="flex justify-end pt-1">
            <button
              type="submit"
              className="px-4 py-2 bg-accent text-card text-xs font-semibold rounded-input hover:opacity-90 shadow-2xs transition-opacity"
            >
              Save Display Name
            </button>
          </div>
        </form>

        {/* 2. Display Toggles (§3.F.5) */}
        <div className="p-3.5 bg-paper rounded-xl border border-ink/8 space-y-3 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-ink text-xs border-b border-ink/6 pb-2">
            <Eye className="w-3.5 h-3.5 text-accent" />
            <span>Display Toggles</span>
          </div>

          <div className="space-y-2">
            {/* Show pipeline toggle */}
            <label className="flex items-center justify-between cursor-pointer py-1">
              <div>
                <span className="font-medium text-ink block text-[11px]">Show Pipeline Stages</span>
                <span className="text-[10px] text-ink/50">Display the 7-stage verification trace panel</span>
              </div>
              <input
                type="checkbox"
                checked={displayPreferences.showPipeline}
                onChange={() => togglePref("showPipeline")}
                className="accent-accent w-4 h-4 cursor-pointer"
              />
            </label>

            {/* Show confidence flags */}
            <label className="flex items-center justify-between cursor-pointer py-1">
              <div>
                <span className="font-medium text-ink block text-[11px]">Show Confidence Flags</span>
                <span className="text-[10px] text-ink/50">Mark tokens below threshold τ with amber ▲</span>
              </div>
              <input
                type="checkbox"
                checked={displayPreferences.showConfidenceFlags}
                onChange={() => togglePref("showConfidenceFlags")}
                className="accent-accent w-4 h-4 cursor-pointer"
              />
            </label>

            {/* Interlinear view on/off */}
            <label className="flex items-center justify-between cursor-pointer py-1">
              <div>
                <span className="font-medium text-ink block text-[11px]">Interlinear View</span>
                <span className="text-[10px] text-ink/50">Show aligned English source above Kannada script</span>
              </div>
              <input
                type="checkbox"
                checked={displayPreferences.showInterlinear}
                onChange={() => togglePref("showInterlinear")}
                className="accent-accent w-4 h-4 cursor-pointer"
              />
            </label>

            {/* Kannada Text Size */}
            <div className="flex items-center justify-between py-1">
              <div>
                <span className="font-medium text-ink block text-[11px]">Kannada Text Size</span>
                <span className="text-[10px] text-ink/50">Adjust script readability scale</span>
              </div>
              <div className="flex gap-1">
                {[
                  { id: "normal", label: "M" },
                  { id: "large", label: "L" },
                  { id: "xlarge", label: "XL" },
                ].map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setKannadaSize(s.id)}
                    className={`px-2 py-0.5 rounded text-[11px] font-mono font-bold transition-colors ${
                      displayPreferences.kannadaTextSize === s.id
                        ? "bg-accent text-card"
                        : "bg-card border border-ink/10 text-ink/70 hover:text-ink"
                    }`}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* 3. System Architecture Card */}
        <div className="p-3 bg-code/50 rounded-xl border border-ink/8 space-y-2 text-[11px] font-mono text-ink/70">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-semibold text-ink">
              <Database className="w-3.5 h-3.5 text-accent" />
              Database
            </span>
            <span className="text-protected font-bold">PostgreSQL / SQLite</span>
          </div>
        </div>
      </div>
    </div>
  );
}
