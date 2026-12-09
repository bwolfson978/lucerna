import { useEffect, useState } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MethodologyProvider, useMethodology } from "@/components/methodology/MethodologyContext";
import { EMPTY_DRAFT } from "@/lib/scenario/draft";
import { PanelSlot } from "../PanelSlot";

const STATUS = { tone: "todo", text: "Add your details" } as const;

function OpenMethodology() {
  const { openSidebar } = useMethodology();
  useEffect(() => openSidebar("brackets"), [openSidebar]);
  return null;
}

function MethodologyState() {
  return <span data-testid="methodology">{useMethodology().isOpen ? "open" : "closed"}</span>;
}

function slot(props: { revealKey?: number; open?: boolean; onHide?: () => void }) {
  return (
    <PanelSlot
      draft={EMPTY_DRAFT}
      status={STATUS}
      revealKey={props.revealKey ?? 0}
      open={props.open ?? true}
      animate={false}
      onShow={() => {}}
      onHide={props.onHide ?? (() => {})}
    />
  );
}

describe("PanelSlot", () => {
  it("leaves focus and the methodology sidebar alone until the panel is revealed", () => {
    render(
      <MethodologyProvider>
        <OpenMethodology />
        <MethodologyState />
        {slot({ revealKey: 0 })}
      </MethodologyProvider>
    );
    expect(screen.getByTestId("methodology")).toHaveTextContent("open");
    expect(screen.getByRole("complementary", { hidden: true })).toHaveClass("lg:hidden");
  });

  it("closes the methodology sidebar and brings focus to the panel when revealed", async () => {
    const { rerender } = render(
      <MethodologyProvider>
        <OpenMethodology />
        <MethodologyState />
        {slot({ revealKey: 0 })}
      </MethodologyProvider>
    );
    rerender(
      <MethodologyProvider>
        <OpenMethodology />
        <MethodologyState />
        {slot({ revealKey: 1 })}
      </MethodologyProvider>
    );
    expect(screen.getByTestId("methodology")).toHaveTextContent("closed");
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 2, hidden: true })).toHaveFocus()
    );
  });

  it("works outside a methodology provider", async () => {
    const { rerender } = render(slot({ revealKey: 0 }));
    rerender(slot({ revealKey: 1 }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 2, hidden: true })).toHaveFocus()
    );
  });

  it("returns focus to the strip when the panel is hidden", async () => {
    const onHide = vi.fn();
    function Folding() {
      const [open, setOpen] = useState(true);
      return slot({
        open,
        onHide: () => {
          onHide();
          setOpen(false);
        },
      });
    }
    render(<Folding />);
    await userEvent.click(screen.getByRole("button", { name: "Hide your scenario", hidden: true }));
    expect(onHide).toHaveBeenCalledOnce();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Show your scenario", hidden: true })).toHaveFocus()
    );
  });
});
