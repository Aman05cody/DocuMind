// Match the backend's stronger signup policy (12 characters).
export function validateCredentials(email, password, signup) {
  return {
    email: !email.trim() ? "Enter your email address." :
      email.trim().length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? "Enter a valid email address." : "",
    password: !password ? "Enter your password." :
      password.length < (signup ? 12 : 8) ? `Use at least ${signup ? 12 : 8} characters.` :
      password.length > 128 ? "Use no more than 128 characters." : "",
  };
}
export const READINESS_WINDOW_MS = 85000;
export const readinessDelay = attempt => Math.min(12000, 1500 * 2 ** Math.min(attempt, 3));
export const accountReady = config => config?.private_configured === true && config?.auth_mode === "accounts";
