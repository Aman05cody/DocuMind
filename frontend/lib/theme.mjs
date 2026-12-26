export const THEME_KEY = "documind-theme";
export function preferredTheme(stored, systemDark) {
  return stored === "light" || stored === "dark" ? stored : systemDark ? "dark" : "light";
}
// Runs before paint, and safely falls back when storage is restricted.
export const themeBootScript = `(()=>{try{const s=localStorage.getItem("documind-theme");document.documentElement.dataset.theme=s==="light"||s==="dark"?s:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}catch{document.documentElement.dataset.theme=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}})()`;
export function toggleTheme(root, storage) {
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try { storage?.setItem(THEME_KEY, next); } catch {}
  return next;
}
