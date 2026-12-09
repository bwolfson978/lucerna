export function PageIntro({ isDemo }: { isDemo: boolean }) {
  if (isDemo) {
    return (
      <div className="flex flex-col gap-3">
        <span className="eyebrow-pine block">Example conversation</span>
        <h1 className="display-heading text-display">
          Meet Margaret. <em>Her window is open.</em>
        </h1>
        <p className="max-w-[620px] text-body leading-relaxed text-text-secondary">
          Margaret, 63, retired from nursing last year with $1.4 million in her 401(k). Here&apos;s
          how she talked it through. Ask your own follow-up questions about her results below.
        </p>
      </div>
    );
  }
  // On desktop the scenario panel carries the heading.
  return (
    <h1 className="display-heading text-display lg:sr-only">
      Run <em>your numbers.</em>
    </h1>
  );
}
