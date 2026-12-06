import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { useToastStore, type ToastType } from "@/stores/toastStore";
import { cn } from "@/utils/cn";

const styles: Record<ToastType, string> = {
  success: "border-emerald-200 bg-white text-[#172B45]",
  error: "border-rose-200 bg-white text-[#172B45]",
  warning: "border-amber-200 bg-white text-[#172B45]",
  info: "border-slate-200 bg-white text-[#172B45]",
};

const icons: Record<ToastType, JSX.Element> = {
  success: <CheckCircle2 className="h-5 w-5 shrink-0 text-[#087F5B]" />,
  error: <XCircle className="h-5 w-5 shrink-0 text-rose-600" />,
  warning: <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600" />,
  info: <Info className="h-5 w-5 shrink-0 text-sky-600" />,
};

export function ToastContainer() {
  const { toasts, dismiss } = useToastStore();
  if (toasts.length === 0) return null;

  return (
    <div
      className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-full max-w-sm flex-col gap-2"
      aria-live="polite"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          className={cn(
            "pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg transition-all",
            styles[t.type]
          )}
        >
          {icons[t.type]}
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-[#172B45]">{t.title}</p>
            {t.message && <p className="mt-0.5 text-xs text-slate-600">{t.message}</p>}
          </div>
          <button
            type="button"
            onClick={() => dismiss(t.id)}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label="Dismiss notification"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  );
}
