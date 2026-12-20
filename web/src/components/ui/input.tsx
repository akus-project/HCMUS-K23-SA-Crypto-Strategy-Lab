import * as React from "react";
import { cn } from "@/lib/utils";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type = "text", ...props }, ref) => (
    <input
      ref={ref}
      type={type}
      className={cn(
        "flex h-9 w-full rounded-[12px] border border-[#dee1e6] bg-[#ffffff] px-3 py-1.5 text-[13px] text-[#0a0b0d] tabular-nums transition-colors placeholder:text-[#7c828a] focus-visible:border-[#0052ff] focus-visible:ring-1 focus-visible:ring-[#0052ff] focus-visible:outline-none disabled:cursor-not-allowed disabled:bg-[#f7f7f7] disabled:opacity-60",
        className,
      )}
      {...props}
    />
  ),
);
Input.displayName = "Input";
