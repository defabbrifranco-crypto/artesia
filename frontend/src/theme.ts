// Tema chiaro o scuro: di serie segue quello del computer o del telefono.
const KEY = "artesia-theme";

export function savedTheme(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function applyTheme(theme: string) {
  if (theme) document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
}

export function saveTheme(theme: string) {
  try {
    if (theme) localStorage.setItem(KEY, theme);
    else localStorage.removeItem(KEY);
  } catch {
    // archiviazione del browser non disponibile: il tema vale fino alla chiusura
  }
  applyTheme(theme);
}
