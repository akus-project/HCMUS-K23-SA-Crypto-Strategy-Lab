import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-full text-[13px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-[#0052ff] focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-60",
  {
    variants: {
      variant: {
        default:
          "border border-transparent bg-[#eef0f3] text-[#0a0b0d] hover:bg-[#dee1e6]",
        ink: "border border-[#0052ff] bg-[#0052ff] text-[#ffffff] hover:border-[#003ecc] hover:bg-[#003ecc] disabled:border-[#a8b8cc] disabled:bg-[#a8b8cc]",
        primary:
          "border border-[#0052ff] bg-[#0052ff] text-[#ffffff] hover:border-[#003ecc] hover:bg-[#003ecc] disabled:border-[#a8b8cc] disabled:bg-[#a8b8cc]",
        outline:
          "border border-[#dee1e6] bg-[#ffffff] text-[#0a0b0d] hover:bg-[#f7f7f7]",
        ghost:
          "border border-transparent bg-transparent text-[#5b616e] hover:bg-[#eef0f3] hover:text-[#0a0b0d]",
        destructive:
          "border border-[#cf202f] bg-[#cf202f] text-[#ffffff] hover:opacity-90",
        link: "border-0 bg-transparent p-0 text-[#0052ff] underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-4 py-1.5",
        sm: "h-7 px-3 py-1 text-xs",
        lg: "h-11 px-5 text-sm",
        icon: "h-9 w-9 p-0",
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
