/**
 * API Service wrapper for NEXUS Backend
 */

const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export async function checkHealth() {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) throw new Error(`Health check failed: ${res.statusText}`);
    return await res.json();
  } catch (err) {
    console.warn("Backend not reachable:", err.message);
    return { status: "offline" };
  }
}

export async function transliterateText(text) {
  const res = await fetch(`${BASE_URL}/api/transliterate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Transliteration failed");
  }
  return await res.json();
}

export async function transliterateBatch(texts) {
  const res = await fetch(`${BASE_URL}/api/transliterate/batch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texts }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Batch transliteration failed");
  }
  return await res.json();
}

export async function transliteratePdf(file, sourceLanguage = null) {
  const formData = new FormData();
  formData.append("file", file);
  if (sourceLanguage) {
    formData.append("source_language", sourceLanguage);
  }
  const res = await fetch(`${BASE_URL}/api/transliterate/pdf`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error?.message || err.detail || res.statusText || "PDF transliteration failed");
  }
  return await res.json();
}

export async function getEvaluationMetrics() {
  try {
    const res = await fetch(`${BASE_URL}/api/evaluation/metrics`);
    if (!res.ok) throw new Error("Failed to fetch evaluation metrics");
    return await res.json();
  } catch (err) {
    console.warn("Using default evaluation metrics:", err.message);
    return null;
  }
}

export async function triggerEvaluationRun() {
  const res = await fetch(`${BASE_URL}/api/evaluation/run`, { method: "POST" });
  if (!res.ok) throw new Error("Failed to run benchmark evaluation");
  return await res.json();
}

// ---------------- Authentication APIs ----------------

// Sign Up asking upfront:
// - Username
// - Enter your mail
// - Password
// - Confirm password
export async function signUpUser({ username, email, password, confirmPassword }) {
  const res = await fetch(`${BASE_URL}/api/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username,
      email,
      password,
      confirm_password: confirmPassword,
    }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Sign up failed");
  }
  return data;
}

// Sign Up with Google:
// - Uses email to derive default username
// - Sends mandatory 6-digit verification code
export async function googleSignUp(email) {
  const res = await fetch(`${BASE_URL}/api/auth/google-signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Google Sign-Up failed.");
  }
  return data;
}

// Verification: User enters 6-digit code received on mail
export async function verifyEmailCode({ email, code }) {
  const res = await fetch(`${BASE_URL}/api/auth/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, code }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Verification code is invalid or expired.");
  }
  return data;
}

export async function resendVerificationCode(email) {
  const res = await fetch(`${BASE_URL}/api/auth/resend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Failed to resend code");
  }
  return data;
}

// Log In:
// - Enter your mail / Username (unique username)
// - Enter your password
export async function loginUser({ identifier, password }) {
  const res = await fetch(`${BASE_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifier, password }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    if (res.status === 403 && data.detail?.needs_verification) {
      const err = new Error(data.detail.message || "Please verify your email.");
      err.needs_verification = true;
      err.email = data.detail.email;
      err.username = data.detail.username;
      throw err;
    }
    throw new Error(typeof data.detail === "string" ? data.detail : "Login failed");
  }
  return data;
}

// Sign in with Google: ONLY works if the mail has already been registered!
export async function googleLoginStrict(email) {
  const res = await fetch(`${BASE_URL}/api/auth/google-login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Google Log In failed.");
  }
  return data;
}

export async function getCurrentUser(token) {
  if (!token) return null;
  const res = await fetch(`${BASE_URL}/api/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) return null;
  return await res.json();
}

export async function updateUserProfile(token, newUsername) {
  const res = await fetch(`${BASE_URL}/api/auth/profile/update`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ new_username: newUsername }),
  });
  const data = await res.json().catch(() => ({ detail: res.statusText }));
  if (!res.ok) {
    throw new Error(data.detail || "Failed to update profile.");
  }
  return data;
}

export { BASE_URL };
