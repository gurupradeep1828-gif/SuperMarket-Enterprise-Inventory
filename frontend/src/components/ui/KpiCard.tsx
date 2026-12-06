import type { ReactNode } from "react";
import { Badge, Card, CardContent, type BadgeTone } from "@/components/ui/primitives";
import { cn } from "@/utils/cn";

interface KpiCardProps {
  label: string;
  value: string | number;
  subtext?: string;
  icon: ReactNode;
  statusLabel?: string;
  statusTone?: BadgeTone;
  accentClass?: string;
}

export function KpiCard({
  label,
  value,
  subtext,
  icon,
  statusLabel,
  statusTone = "neutral",
  accentClass = "bg-slate-100 text-[#172B45]",
}: KpiCardProps) {
  return (
    <Card className="transition-shadow hover:shadow-sm">
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-2">
          <p className="text-xs font-medium text-slate-500">{label}</p>
          <div className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", accentClass)}>
            {icon}
          </div>
        </div>
        <div className="mt-2 flex items-baseline justify-between gap-2">
          <p className="text-xl font-bold tracking-tight text-[#172B45]">{value}</p>
          {statusLabel && <Badge tone={statusTone}>{statusLabel}</Badge>}
        </div>
        {subtext && <p className="mt-1 text-xs text-slate-500">{subtext}</p>}
      </CardContent>
    </Card>
  );
}
