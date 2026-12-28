// Frontend feature flags.
//
// AUTH_ENABLED: NEXUS V1 opens directly to the application for local academic
// demonstration. Login, sign-up and Google sign-in are deferred to a later
// version. The full authentication implementation is kept (pages/Auth.jsx,
// services/api.js, backend /api/v1/auth/*). To restore it, start the frontend
// with VITE_AUTH_ENABLED=true (see DEMO_AUTH_CHANGES.md).
export const AUTH_ENABLED = import.meta.env.VITE_AUTH_ENABLED === "true";

// Local identity shown in the UI when authentication is disabled.
export const DEMO_USER = { username: "Demo", email: "Local demo · no login" };
