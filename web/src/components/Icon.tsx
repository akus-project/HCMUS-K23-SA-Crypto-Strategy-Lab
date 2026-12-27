import {
  BarChart3,
  CandlestickChart,
  Newspaper,
  Settings,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";

const icons = {
  candles: CandlestickChart,
  spark: Sparkles,
  bars: BarChart3,
  news: Newspaper,
  settings: Settings,
} as const;

export type IconName = keyof typeof icons;

export function Icon({
  name,
  className,
}: {
  name: IconName;
  className?: string;
}) {
  const Component = icons[name];
  return (
    <Component
      className={cn("icon h-[18px] w-[18px] shrink-0", className)}
      strokeWidth={1.75}
      aria-hidden="true"
    />
  );
}
