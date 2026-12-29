/* Piccole cose da ricordare fra un avvio e l'altro. Se la memoria non c'è, pazienza. */

export function read<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem(`artesia.${key}`);
    return value === null ? fallback : (JSON.parse(value) as T);
  } catch {
    return fallback;
  }
}

export function write(key: string, value: unknown) {
  try {
    if (value === null) localStorage.removeItem(`artesia.${key}`);
    else localStorage.setItem(`artesia.${key}`, JSON.stringify(value));
  } catch {
    /* niente da fare */
  }
}
