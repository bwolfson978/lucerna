import Link from "next/link";
import posthog from "posthog-js";

export function DemoCta({ onRestart }: { onRestart: () => void }) {
  return (
    <div className="relative flex flex-col gap-default overflow-hidden rounded-[26px] bg-pine-deep p-comfortable sm:flex-row sm:items-center sm:justify-between sm:p-section">
      <div className="dark-wash" />
      <div className="relative flex flex-col gap-1">
        <h2 className="font-serif text-[24px] font-semibold leading-tight text-white">
          Ready to try yours?
        </h2>
        <p className="text-body-sm text-pine-haze">
          Tell the assistant about your situation and see your own schedule.
        </p>
      </div>
      <div className="relative flex flex-col gap-2 sm:flex-row">
        <Link
          href="/calculator"
          className="btn-paper"
          onClick={() =>
            posthog.capture("cta_clicked", { cta: "try_yours", source: "demo_conversation" })
          }
        >
          Discuss your numbers
        </Link>
        <button type="button" className="btn-outline-paper" onClick={onRestart}>
          Replay example
        </button>
      </div>
    </div>
  );
}
