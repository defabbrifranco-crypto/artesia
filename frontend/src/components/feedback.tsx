// Avvisi a scomparsa, finestre di dialogo e richieste di conferma.
import { X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

type Tone = "ok" | "error";
const ToastContext = createContext<(text: string, tone?: Tone) => void>(() => {});
export const useToast = () => useContext(ToastContext);

type Question = { title: string; text?: string; action: string; danger?: boolean };
const ConfirmContext = createContext<(question: Question) => Promise<boolean>>(async () => false);
export const useConfirm = () => useContext(ConfirmContext);

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} className="dialog" onClose={onClose} aria-label={title}>
      <header>
        <h2>{title}</h2>
        <button type="button" className="icon" onClick={onClose} aria-label="Chiudi">
          <X size={20} />
        </button>
      </header>
      {children}
    </dialog>
  );
}

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; text: string; tone: Tone }[]>([]);
  const [pending, setPending] = useState<{ question: Question; answer: (yes: boolean) => void } | null>(null);

  const toast = useCallback((text: string, tone: Tone = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((list) => [...list, { id, text, tone }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), tone === "error" ? 8000 : 3500);
  }, []);

  const confirm = useCallback(
    (question: Question) => new Promise<boolean>((answer) => setPending({ question, answer })),
    [],
  );

  // le finestre di dialogo stanno sopra a tutto: gli avvisi devono salire al loro livello per vedersi
  const tray = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = tray.current;
    if (!el || typeof el.showPopover !== "function") return;
    if (el.matches(":popover-open")) el.hidePopover();
    if (toasts.length) el.showPopover();
  }, [toasts]);

  const reply = (yes: boolean) => {
    pending?.answer(yes);
    setPending(null);
  };

  return (
    <ToastContext.Provider value={toast}>
      <ConfirmContext.Provider value={confirm}>
        {children}
        {pending && (
          <Dialog title={pending.question.title} onClose={() => reply(false)}>
            {pending.question.text && <p>{pending.question.text}</p>}
            <div className="actions">
              <button type="button" className="btn secondary" onClick={() => reply(false)}>
                Annulla
              </button>
              <button
                type="button"
                className={pending.question.danger ? "btn destructive" : "btn primary"}
                onClick={() => reply(true)}
              >
                {pending.question.action}
              </button>
            </div>
          </Dialog>
        )}
        <div ref={tray} popover="manual" className="toasts" role="status" aria-live="polite">
          {toasts.map((t) => (
            <p key={t.id} className={`toast ${t.tone}`}>
              {t.text}
            </p>
          ))}
        </div>
      </ConfirmContext.Provider>
    </ToastContext.Provider>
  );
}
