/**
 * Authentication Service - Updated for Role-Based Auth
 * ======================================================
 * Works with the new `users` table (role: worker/cdpo/supervisor).
 * No OTP step — direct phone login for hackathon demo.
 *
 * Replace your existing src/services/auth.service.ts with this file.
 */

import api from './api';
import { API_ENDPOINTS } from '@/constants';

// ── Session type ───────────────────────────────────────────────────────────

export interface AuthSession {
  user_id:      string;
  worker_id:    string;    // alias for user_id — backward compat
  full_name:    string;
  worker_name:  string;    // alias for full_name — backward compat
  role:         "worker" | "cdpo" | "supervisor";
  phone:        string;
  awc_code?:    number;
  center_id:    string;    // awc_code as string — backward compat
  center_name:  string;
  district?:    string;
  mandal?:      string;
  loginTime:    string;
}

// ── Storage keys ──────────────────────────────────────────────────────────

const SESSION_KEY = "baalvikas_session";

function saveSession(s: AuthSession): void {
  localStorage.setItem(SESSION_KEY, JSON.stringify(s));
  // Keep old keys alive so existing pages don't break
  localStorage.setItem("worker_id",   s.user_id);
  localStorage.setItem("worker_name", s.full_name);
  localStorage.setItem("center_id",   s.center_id);
  localStorage.setItem("center_name", s.center_name);
  localStorage.setItem("user_role",   s.role);
  localStorage.setItem("district",    s.district || "");
}

function clearSession(): void {
  localStorage.removeItem(SESSION_KEY);
  ["worker_id","worker_name","center_id","center_name","user_role","district"].forEach(
    k => localStorage.removeItem(k)
  );
}

// ── Auth Service ───────────────────────────────────────────────────────────

export class AuthService {

  /**
   * Login with phone number.
   * No OTP needed — backend looks up phone in users table.
   */
  static async login(phone: string, _otp?: string): Promise<AuthSession> {
    if (!phone || phone.replace(/\D/g, "").length < 10) {
      throw new Error("Invalid phone number");
    }

    const response = await api.post<any>(
      API_ENDPOINTS.AUTH.LOGIN,
      { phone }
    );

    if (!response.success) {
      throw new Error(response.message || "Login failed");
    }

    const session: AuthSession = {
      user_id:     response.user_id,
      worker_id:   response.user_id,              // backward compat
      full_name:   response.full_name,
      worker_name: response.full_name,            // backward compat
      role:        response.role || "worker",
      phone:       phone,
      awc_code:    response.awc_code,
      center_id:   response.awc_code?.toString() ?? response.user_id,
      center_name: response.center_name || "",
      district:    response.district,
      mandal:      response.mandal,
      loginTime:   new Date().toISOString(),
    };

    saveSession(session);
    console.log("[Auth] Login successful:", session.full_name, "| role:", session.role);
    return session;
  }

  /**
   * Mock sendOTP — no-op for demo, kept for backward compat
   * with pages that call AuthService.sendOTP() first.
   */
  static async sendOTP(phone: string): Promise<void> {
    if (!phone || phone.replace(/\D/g, "").length < 10) {
      throw new Error("Invalid phone number");
    }
    // No real OTP in hackathon demo — just simulate delay
    await new Promise(r => setTimeout(r, 300));
    console.log("[Auth] OTP step bypassed for demo");
  }

  /** Logout */
  static async logout(): Promise<void> {
    try {
      await api.post(API_ENDPOINTS.AUTH.LOGOUT);
    } catch {
      // Non-critical
    } finally {
      clearSession();
    }
  }

  /** Get current session */
  static getSession(): AuthSession | null {
    try {
      const raw = localStorage.getItem(SESSION_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  /** Is logged in */
  static isAuthenticated(): boolean {
    const s = this.getSession();
    return s !== null && !!s.user_id;
  }

  /** Get home route based on role */
  static getHomeRoute(): string {
    const role = this.getSession()?.role;
    return (role === "cdpo" || role === "supervisor") ? "/cdpo" : "/dashboard";
  }

  /** Get worker profile */
  static async getProfile(): Promise<any> {
    const session = this.getSession();
    if (!session) throw new Error("Not authenticated");
    return api.get(`${API_ENDPOINTS.AUTH.PROFILE}?user_id=${session.user_id}`);
  }
}

// ── Standalone helpers (used by existing pages) ────────────────────────────

export function getWorkerId(): string {
  return localStorage.getItem("worker_id") || "";
}

export function getWorkerName(): string {
  return localStorage.getItem("worker_name") || "";
}

export function getCenterId(): string {
  return localStorage.getItem("center_id") || "";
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

// Backward compat aliases used by existing pages
export const saveAuthSession = (s: AuthSession) => {
  localStorage.setItem(SESSION_KEY, JSON.stringify(s));
};
export const clearAuthSession = clearSession;
export const getAuthSession   = () => AuthService.getSession();
export const isAuthenticated  = () => AuthService.isAuthenticated();

export default AuthService;