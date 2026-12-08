import { render, screen } from "@testing-library/react";
import { IconTile } from "@lucerna/ui";

it("names the tile when it carries meaning on its own", () => {
  render(<IconTile glyph="scenario" seal="done" label="Saved scenario" />);
  expect(screen.getByRole("img", { name: "Saved scenario" })).toBeInTheDocument();
});

it("stays out of the accessibility tree when the words beside it say the same", () => {
  const { container } = render(<IconTile glyph="search" seal="draft" />);
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(container.firstElementChild).toHaveAttribute("aria-hidden", "true");
});

it("draws a seal only when one is given", () => {
  const { container, rerender } = render(<IconTile glyph="optimizer" />);
  expect(container.querySelector('[data-ui="icon-seal"]')).toBeNull();
  rerender(<IconTile glyph="optimizer" seal="best" />);
  expect(container.querySelector('[data-ui="icon-seal"]')).not.toBeNull();
});
