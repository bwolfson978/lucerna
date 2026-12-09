import type { Meta, StoryObj } from "@storybook/react";
import { IconTile, type IconGlyph, type IconSeal } from "@lucerna/ui";

const meta: Meta<typeof IconTile> = {
  title: "Shared cards/IconTile",
  component: IconTile,
  args: { glyph: "optimizer", seal: "best", size: 44 },
  argTypes: {
    glyph: { control: "select", options: ["agent", "inputs", "optimizer", "scenario", "search"] },
    seal: { control: "select", options: [undefined, "best", "done", "draft", "lock"] },
    size: { control: { type: "range", min: 24, max: 96, step: 4 } },
  },
  decorators: [
    (Story) => (
      <div className="bg-card p-8">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof IconTile>;

/** One tile: a glyph for what it is, a seal for its state. */
export const Default: Story = {};

/** No seal: the glyph alone. */
export const GlyphOnly: Story = { args: { glyph: "scenario", seal: undefined } };

const ALL: { glyph: IconGlyph; seal: IconSeal; name: string }[] = [
  { glyph: "inputs", seal: "draft", name: "Describe" },
  { glyph: "optimizer", seal: "best", name: "Optimize" },
  { glyph: "scenario", seal: "done", name: "Keep" },
  { glyph: "scenario", seal: "lock", name: "Sign in" },
  { glyph: "search", seal: "draft", name: "No match" },
  { glyph: "agent", seal: "draft", name: "Your agent" },
];

/** Every glyph and seal in use, at the sizes the app shows them. */
export const Family: Story = {
  render: () => (
    <div className="flex flex-col gap-8">
      {[56, 44, 32].map((size) => (
        <div key={size} className="flex flex-wrap items-start gap-8">
          {ALL.map((tile) => (
            <div key={tile.name} className="flex w-20 flex-col items-center gap-3.5">
              <IconTile glyph={tile.glyph} seal={tile.seal} size={size} />
              <span className="eyebrow">{tile.name}</span>
            </div>
          ))}
        </div>
      ))}
    </div>
  ),
};
