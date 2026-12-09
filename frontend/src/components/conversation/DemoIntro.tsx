import { Card } from "@/components/ui/card";

export function DemoIntro({ error, onRetry }: { error: boolean; onRetry: () => void }) {
  if (!error) return null;
  return (
    <Card className="border-negative">
      <p className="text-body text-negative">We couldn&apos;t load the example conversation.</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-default text-body-sm font-medium text-accent hover:text-accent-hover"
      >
        Try again
      </button>
    </Card>
  );
}
