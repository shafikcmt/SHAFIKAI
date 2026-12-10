import { brandName } from "@/lib/config";
import { cn } from "@/lib/utils";

/** Logo mark from the design canvas: outlined cyan square with the brand initial. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px] border border-accent font-display font-bold text-accent",
        className,
      )}
    >
      {brandName.charAt(0)}
    </span>
  );
}
