import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useToast } from "../components/feedback";
import { api } from "./client";
import type { Registry } from "./types";

export function useGet<T>(url: string, enabled = true) {
  return useQuery({ queryKey: [url], queryFn: () => api.get<T>(url), enabled });
}

export function useRegistry() {
  return useQuery({ queryKey: ["kinds"], queryFn: () => api.get<Registry>("/api/kinds"), staleTime: Infinity });
}

/** Una modifica: al termine aggiorna i dati a schermo e mostra l'esito. */
export function useAction<V = void, R = unknown>(
  run: (variables: V) => Promise<R>,
  // queue: le modifiche con lo stesso nome partono una alla volta, nell'ordine in cui sono chieste
  // forget: indirizzo della voce eliminata, da non richiedere di nuovo mentre si lascia la pagina
  options: { done?: string; onDone?: (result: R) => void; queue?: string; forget?: string } = {},
) {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: run,
    scope: options.queue ? { id: options.queue } : undefined,
    onSuccess: (result) => {
      if (options.forget) queryClient.removeQueries({ queryKey: [options.forget], exact: true });
      if (options.done) toast(options.done);
      options.onDone?.(result);
    },
    onError: (error: Error) => toast(error.message, "error"),
    // anche dopo un errore: un'operazione a più passi può essere riuscita a metà
    onSettled: () => queryClient.invalidateQueries(),
  });
}

export function useDebounced<T>(value: T, delay = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
