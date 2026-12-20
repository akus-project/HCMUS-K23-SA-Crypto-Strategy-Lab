import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  wrapperClassName?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  ({ className, wrapperClassName, children, ...props }, ref) => (
    <div className={cn("relative inline-flex items-center", wrapperClassName)}>
      <select
        ref={ref}
        className={cn(
          "h-9 w-full appearance-none rounded-[12px] border border-[#dee1e6] bg-[#ffffff] py-1.5 pr-8 pl-3 text-[13px] text-[#0a0b0d] transition-colors focus-visible:border-[#0052ff] focus-visible:ring-1 focus-visible:ring-[#0052ff] focus-visible:outline-none disabled:cursor-not-allowed disabled:bg-[#f7f7f7] disabled:opacity-60 [&>option]:bg-[#ffffff] [&>option]:text-[#0a0b0d]",
          className,
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        aria-hidden="true"
        className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-[#5b616e]"
      />
    </div>
  ),
);
Select.displayName = "Select";
