/**
 * lib/auth.ts — Session management
 * Updated for role-based schema (users table, awc_code, role)
 * All old exports kept so existing service files don't break.
 */

const SESSION_KEY = "baalvikas_session";

export interface AuthSession {
  // New fields
  user_id:      string;
  full_name:    string;
  role:         "worker" | "cdpo" | "supervisor";
  awc_code?:    number;
  center_name:  string;
  district?:    string;
  mandal?:      string;
  phone:        string;
  loginTime:    string;
  // Backward-compat aliases
  worker_id:    string;
  worker_name:  string;
  center_id:    string;   // awc_code as string
}

// ── Storage ───────────────────────────────────────────────────────────────

export function saveAuthSession(session: AuthSession): void {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  localStorage.setItem("worker_id",   session.user_id);
  localStorage.setItem("worker_name", session.full_name);
  localStorage.setItem("center_id",   session.center_id);
  localStorage.setItem("center_name", session.center_name);
  localStorage.setItem("user_role",   session.role);
  localStorage.setItem("district",    session.district || "");
}

export function getAuthSession(): AuthSession | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearAuthSession(): void {
  localStorage.removeItem(SESSION_KEY);
  ["worker_id","worker_name","center_id","center_name","user_role","district"].forEach(
    k => localStorage.removeItem(k)
  );
}

export function isAuthenticated(): boolean {
  const s = getAuthSession();
  return s !== null && !!s.user_id;
}

// ── Quick-access helpers (used by service files) ──────────────────────────

/** Returns user UUID */
export function getWorkerId(): string {
  return localStorage.getItem("worker_id") || "";
}

/** Returns awc_code as string e.g. "1001" */
export function getCenterId(): string {
  return localStorage.getItem("center_id") || "";
}

export function getWorkerName(): string {
  return localStorage.getItem("worker_name") || "";
}

export function getCenterName(): string {
  return localStorage.getItem("center_name") || "";
}

export function getUserRole(): string {
  return localStorage.getItem("user_role") || "worker";
}

export function getDistrict(): string {
  return localStorage.getItem("district") || "";
}

export function isWorker(): boolean {
  return getUserRole() === "worker";
}

export function isCDPO(): boolean {
  const r = getUserRole();
  return r === "cdpo" || r === "supervisor";
}

// ── Validation (kept for backward compat) ────────────────────────────────

export function validateSession(session: AuthSession): boolean {
  return !!session.user_id && !!session.phone;
}

export function isSessionExpired(): boolean {
  const session = getAuthSession();
  if (!session?.loginTime) return true;
  const hours = (Date.now() - new Date(session.loginTime).getTime()) / 3_600_000;
  return hours > 24;
}

export function requireAuth(): AuthSession {
  const session = getAuthSession();
  if (!session) throw new Error("Not authenticated. Please login.");
  if (isSessionExpired()) {
    clearAuthSession();
    throw new Error("Session expired. Please login again.");
  }
  return session;
}

// STORAGE_KEYS kept for any imports that reference it
export const STORAGE_KEYS = {
  AUTH_SESSION: SESSION_KEY,
  WORKER_ID:    "worker_id",
  CENTER_ID:    "center_id",
};