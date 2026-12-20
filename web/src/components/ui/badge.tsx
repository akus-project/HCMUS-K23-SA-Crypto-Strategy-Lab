import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-[var(--mono)] text-[11px] font-semibold leading-tight whitespace-nowrap tabular-nums",
  {
    variants: {
      variant: {
        default: "border-transparent bg-[#eef0f3] text-[#0a0b0d]",
        positive: "border-[#dee1e6] bg-[#ffffff] text-[#05b169]",
        negative: "border-[#dee1e6] bg-[#ffffff] text-[#cf202f]",
        warning: "border-[#dee1e6] bg-[#ffffff] text-[#9a6e00]",
        info: "border-[#dee1e6] bg-[#ffffff] text-[#0052ff]",
        ink: "border-[#0052ff] bg-[#0052ff] text-[#ffffff]",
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
