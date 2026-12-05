/**
 * Real-time streaming client for NEXUS pipeline events (§7).
 *
 * Production behaviour: connects to the FastAPI WebSocket endpoint and streams
 * the backend's real events. There is intentionally no local demo/fallback
 * transliteration here — if the backend is unreachable or stalls the caller
 * receives a clear error instead of fabricated output.
 */

const WS_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000")
  .replace(/^http/, "ws");

const CONNECT_TIMEOUT_MS = 8000;
const REQUEST_TIMEOUT_MS = 30000;

/**
 * Open a WebSocket to the NEXUS transliteration endpoint.
 *
 * @param {string} text Source English text.
 * @param {(event: object) => void} onEvent Called for every backend event
 *   (stage, token, span, done). `error` events are converted to onError.
 * @param {(message: string) => void} onError Called exactly once on any
 *   connection/backend failure.
 * @param {(event: object) => void} onDone Called exactly once with the backend
 *   completion event.
 * @returns {() => void} Cancellation/cleanup function.
 */
export function streamTransliteration(text, onEvent, onError, onDone) {
  let socket = null;
  let settled = false; // a done or error has been delivered
  let opened = false;
  let deadlineTimer = null;

  const clearDeadline = () => {
    if (deadlineTimer !== null) {
      clearTimeout(deadlineTimer);
      deadlineTimer = null;
    }
  };

  const armDeadline = (ms, message) => {
    clearDeadline();
    deadlineTimer = setTimeout(() => {
      if (!settled) fail(message);
    }, ms);
  };

  const closeSocket = () => {
    try {
      socket?.close();
    } catch {
      /* ignore */
    }
  };

  const fail = (message) => {
    if (settled) return;
    settled = true;
    clearDeadline();
    closeSocket();
    if (onError) onError(message);
  };

  try {
    socket = new WebSocket(`${WS_BASE}/ws/transliterate`);
  } catch (err) {
    if (onError) {
      onError(
        `Unable to open a WebSocket connection to the NEXUS backend: ${err.message}`
      );
    }
    return () => {};
  }

  // Guard against a hung handshake (backend down, wrong host, blocked port).
  armDeadline(
    CONNECT_TIMEOUT_MS,
    "Connection to the NEXUS backend timed out. Make sure the FastAPI server is running and VITE_API_URL is correct."
  );

  socket.onopen = () => {
    opened = true;
    // Guard against a backend that accepts the socket but never finishes.
    armDeadline(
      REQUEST_TIMEOUT_MS,
      "The transliteration request timed out before the backend completed."
    );
    try {
      socket.send(JSON.stringify({ text }));
    } catch (err) {
      fail(`Failed to send the transliteration request: ${err.message}`);
    }
  };

  socket.onmessage = (messageEvent) => {
    if (settled) return;

    let data;
    try {
      data = JSON.parse(messageEvent.data);
    } catch (err) {
      fail(`Received a malformed event from the backend: ${err.message}`);
      return;
    }

    if (!data || typeof data !== "object") {
      fail("Received an unexpected event from the backend.");
      return;
    }

    // Backend-reported failure (validation, pipeline exception, etc.).
    if (data.type === "error") {
      fail(data.message || "The backend reported an error.");
      return;
    }

    if (onEvent) onEvent(data);

    if (data.type === "done") {
      settled = true;
      clearDeadline();
      if (onDone) onDone(data);
      closeSocket();
    }
  };

  socket.onerror = () => {
    // `fail` is idempotent, so the follow-up onclose cannot produce a second
    // error or leave the UI spinner running.
    if (!opened) {
      fail(
        "Could not connect to the NEXUS backend WebSocket. Make sure the FastAPI server is running."
      );
    } else {
      fail("WebSocket connection error while transliterating.");
    }
  };

  socket.onclose = (closeEvent) => {
    clearDeadline();
    if (settled) return;

    if (!opened) {
      fail(
        "Could not connect to the NEXUS backend. Make sure the FastAPI server is running."
      );
      return;
    }

    const reason = closeEvent?.reason ? `: ${closeEvent.reason}` : ".";
    fail(`Connection closed unexpectedly before transliteration completed${reason}`);
  };

  return () => {
    settled = true;
    clearDeadline();
    closeSocket();
  };
}
