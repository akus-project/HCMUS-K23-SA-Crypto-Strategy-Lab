import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-[var(--r-control)] text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-[var(--accent)] focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-55",
  {
    variants: {
      variant: {
        default:
          "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-2)]",
        ink: "border border-[var(--text)] bg-[var(--text)] text-[var(--surface)] hover:opacity-90",
        primary:
          "border border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-ink)] hover:opacity-90",
        outline:
          "border border-[var(--border)] bg-transparent text-[var(--text)] hover:bg-[var(--surface-2)]",
        ghost:
          "border border-transparent bg-transparent text-[var(--text-2)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]",
        destructive:
          "border border-[var(--negative)] bg-[var(--negative)] text-[var(--accent-ink)] hover:opacity-90",
        link: "border-0 bg-transparent p-0 text-[var(--accent)] underline-offset-4 hover:underline",
      },
      size: {
        default: "h-[30px] px-2.5 py-1",
        sm: "h-[26px] px-2 py-0.5 text-xs",
        lg: "h-9 px-3.5 text-sm",
        icon: "h-[30px] w-[30px] p-0",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

export interface ButtonProps
  extends
    React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  ),
);
Button.displayName = "Button";

export { buttonVariants };
