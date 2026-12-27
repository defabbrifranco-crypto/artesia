export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin" };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(0, "offline", "ARTESIA non risponde. Controlla che sia avviata sul PC.");
  }
  if (response.status === 204) return undefined as T;

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = data?.error;
    if (response.status === 401 && error?.code === "unauthenticated") {
      window.dispatchEvent(new Event("artesia:accesso-richiesto"));
    }
    const fields = Array.isArray(error?.details)
      ? error.details.map((d: { message?: string }) => d.message).filter(Boolean)
      : [];
    const message = [error?.message ?? `Errore ${response.status}`, ...fields].join(" ");
    throw new ApiError(response.status, error?.code ?? "error", message, error?.details);
  }
  return data as T;
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T = unknown>(url: string, body?: unknown) => request<T>("POST", url, body),
  patch: <T = unknown>(url: string, body: unknown) => request<T>("PATCH", url, body),
  put: <T = unknown>(url: string, body: unknown) => request<T>("PUT", url, body),
  del: <T = unknown>(url: string) => request<T>("DELETE", url),
};

export const photoUrl = (id: number, variant: "thumb" | "large" | "original" = "thumb") =>
  `/api/photos/${id}/image?variant=${variant}`;
