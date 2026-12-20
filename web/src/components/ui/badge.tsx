import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-[var(--mono)] text-[11px] font-semibold leading-tight whitespace-nowrap tabular-nums",
  {
    variants: {
      variant: {
        default: "border-transparent bg-[var(--surface-3)] text-[var(--text)]",
        positive:
          "border-[var(--border)] bg-[var(--surface)] text-[var(--positive)]",
        negative:
          "border-[var(--border)] bg-[var(--surface)] text-[var(--negative)]",
        warning:
          "border-[var(--border)] bg-[var(--surface)] text-[var(--warning)]",
        info: "border-[var(--border)] bg-[var(--surface)] text-[var(--info)]",
        ink: "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-ink)]",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends
    React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant, className }))} {...props} />
  );
}

export { badgeVariants };
