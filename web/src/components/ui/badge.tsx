import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center rounded-lg px-1.5 py-0.5 text-xs font-medium", {
  variants: {
    variant: {
      ok: "bg-[#e7f6ef] text-[#2f7d5a]",
      bad: "bg-[#fdecec] text-[#c45c5c]",
    },
  },
  defaultVariants: { variant: "ok" },
});

function Badge({
  className,
  variant,
  ...props
}: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge };
