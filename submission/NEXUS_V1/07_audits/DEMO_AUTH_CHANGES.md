# NEXUS V1: Demo Access Changes (authentication disabled in the frontend)

Date: 2026-12-26. Goal: the examiner opens the frontend URL and starts using NEXUS immediately, with no login.
Reason: Google OAuth does not work with the current account, and login is not needed for a local academic demonstration.

## 1. Approach: a feature flag, nothing deleted

All authentication was gated by **one line** in `frontend/src/App.jsx`
(`if (!currentUser || !authToken) return <Auth … />`). There is no router, route guard library or OAuth SDK dependency.
The smallest safe change was to add one flag:

```js
// frontend/src/config.js
export const AUTH_ENABLED = import.meta.env.VITE_AUTH_ENABLED === "true";   // default: off
export const DEMO_USER = { username: "Demo", email: "Local demo · no login" };
```

With the flag **off** (the default) the app opens directly as a local “Demo” user. With `VITE_AUTH_ENABLED=true` the original behaviour returns
unchanged. The authentication code itself (`pages/Auth.jsx`, the login/sign-up/Google functions in `services/api.js`, and the backend `/api/v1/auth/*`) was **kept as it is**.

## 2. What is disabled (flag off)

| Feature | Before | Now |
|---|---|---|
| Login / sign-up / e-mail verification page (`pages/Auth.jsx`) | Shown to every visitor without a stored token | Not shown. The root URL opens the main NEXUS workspace. |
| “Sign in / Sign up with Google” buttons | On the Auth page | Not reachable (they live only on the Auth page) |
| Forgot-password / password reset | Did not exist | No change |
| Session check on load (`GET /api/auth/me`) | Ran when a stored token existed | Skipped |
| Settings → profile form (username edit, e-mail, “Verified” badge) | Shown | Hidden; a “Local demo mode” notice is shown instead |
| Settings → “Database: Supabase PostgreSQL 17 / Email: Gmail SMTP (Active)” card | Shown | Hidden (account infrastructure that is not running locally) |
| Settings → “Log Out” button | Shown | Hidden |
| Tooltips and command palette text “Settings & Log Out / sign out” | Shown | Now read “Settings” |
| Sidebar profile card | Logged-in username and e-mail | “Demo · Local demo · no login” |

**Unchanged:** transliteration (Phonetic E1, PRISM E2, STAIR E3, fusion and ranking), chats and history, saved phrases, corrections,
display preferences, the Proof / Inspector / Tuning / Batch / Metrics panels, Saved / Seed / Review, the command palette, and all styling.
History, phrases and corrections were already kept in the browser (`localStorage`), so they work without an account.

## 3. Files changed

| File | Change |
|---|---|
| `frontend/src/config.js` | **New.** `AUTH_ENABLED` flag and `DEMO_USER` |
| `frontend/src/App.jsx` | +4/−2 lines: import the flag; start as `DEMO_USER` when off; skip the session check; gate `<Auth>` behind `AUTH_ENABLED`; pass `authEnabled` to Settings |
| `frontend/src/components/SettingsModal.jsx` | New `authEnabled` prop (default `true`). When it is `false`: demo notice shown; profile form, account-infrastructure card and Log Out hidden |
| `frontend/src/components/Sidebar.jsx` | Tooltip text depends on the flag (3 strings) |
| `frontend/src/components/CommandPalette.jsx` | Settings entry title and subtitle depend on the flag |
| `README.md` | Direct-access note; Latin-only chat box note |
| `DEMO_GUIDE.md` (+ submission copy) | Rows with Kannada input now point to the API docs page (see §6) |

Originals: `artifacts/demo_auth_changes/original/`. Unified diff: `artifacts/demo_auth_changes/frontend_auth_flag.patch`.
`frontend/dist/` (git-ignored build output) was rebuilt by `vite build` during verification.

## 4. Backend authentication: **not changed**

The endpoints were inspected (`app/api/deps.py`, `app/api/v1/endpoints/*`):

| Endpoint | Auth | Used by the frontend? |
|---|---|---|
| `POST /api/v1/transliterate`, `/batch`, `WS /ws/transliterate`, `/health*`, `/engines`, `/metrics`, `/evaluation/*`, `/feedback` | **none** (public) | yes (transliterate, stream, health, evaluation) |
| `/history` | optional (works as a guest) | no (the frontend keeps history in `localStorage`) |
| `/phrases`, `/settings` | required Bearer token (401 without one) | **no** |
| `/auth/*` | login/sign-up endpoints | only from the Auth page (now not shown) |

So no backend change was needed. Token checks on `/phrases` and `/settings` remain in force, no admin or database endpoint was exposed,
and `git diff HEAD -- app src` is identical to before (sha256 `5b8fb873…`). The backend still binds to `127.0.0.1` in the documented commands (local only).
No OAuth secrets were printed or removed. No Google OAuth package was installed in the frontend, so there was nothing to uninstall.

## 5. How to restore authentication

```bash
# temporary: one run
cd frontend && VITE_AUTH_ENABLED=true npm run dev
# permanent: add this line to frontend/.env.local, then restart Vite
VITE_AUTH_ENABLED=true
```
To remove the flag completely, apply `artifacts/demo_auth_changes/frontend_auth_flag.patch` in reverse (`patch -R -p0 …`), or restore the four files
from `artifacts/demo_auth_changes/original/` and delete `frontend/src/config.js`. Google sign-in additionally needs a working OAuth setup on the backend.

## 6. Tests performed (2026-12-26)

| Test | Result |
|---|---|
| `vite build` (production bundle) | ✅ built, no errors |
| Backend running, PRISM | ✅ `/api/v1/health/ready` → `ready: true`, PRISM available, step 9000 |
| Headless Chrome, **fresh profile (no stored token)**, open `http://127.0.0.1:5173/` | ✅ no login page (no “Google / Log In / Sign Up / Password” text); the main workspace is shown |
| Transliteration through the UI | ✅ Computer science → ಕಂಪ್ಯೂಟರ್ ಸೈನ್ಸ್; Rahul Bhuvanesh Lakshmi → ರಾಹುಲ್ ಭುವನೇಶ್ ಲಕ್ಷ್ಮೀ; Machine learning and DNA → ಮಷೀನ್ ಲರ್ನಿಂಗ್ ಅಂಡ್ ಡಿಎನ್ಎ (8-stage pipeline trace shows “PRISM available”) |
| Settings modal | ✅ demo notice shown; no Log Out, profile form or Supabase card; display preferences work |
| Panels and pages: Inspector, Tuning, Saved, Seed, Review, Chats | ✅ opened |
| Browser console | ✅ **0 errors, 0 warnings** across the whole session |
| Backend log | ✅ no errors from the UI test. The only non-200 lines are a `/favicon.ico` 404 and earlier Google-login 400s / a sign-up 201 from manual testing before this change. The Kafka “localhost:9092” line is the optional feedback queue. |
| `pytest tests/` (includes `test_auth.py`; backend auth still works) | ✅ **273 passed, 111 subtests** |

**Observed, not changed (it is unrelated to authentication):** the chat box rejects any input containing non-Latin characters
(`Composer.jsx`: “NEXUS accepts English text in Latin script only.”). Mixed Kannada–English sentences work through the API
(`/docs`), and `DEMO_GUIDE.md` now says so.
Screenshots: `artifacts/demo_auth_changes/screenshots/`.
