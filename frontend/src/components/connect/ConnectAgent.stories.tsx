import type { Meta, StoryObj } from "@storybook/react";
import { ConnectAgentChooser } from "./ConnectAgent";
import { ConnectAgentSheetButton } from "./ConnectAgentMenu";

const meta: Meta<typeof ConnectAgentChooser> = {
  title: "Connect/ConnectAgentChooser",
  component: ConnectAgentChooser,
  parameters: { layout: "padded" },
  args: { surface: "header" },
  decorators: [
    (Story) => (
      <div className="max-w-[400px] rounded-[20px] border border-border bg-white p-5">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof ConnectAgentChooser>;

/** As the header's popover shows it. Press "Add to Claude" to see the opened state. */
export const Default: Story = {};

/** The ChatGPT steps open, with the server URL to paste. */
export const ChatGptSteps: Story = { args: { defaultOpen: "chatgpt" } };

/** The setup prompt for another AI agent, shown after it is copied. */
export const SetupPrompt: Story = { args: { defaultOpen: "other" } };

/** On /connect, under the headline: no link back to the page it is on. */
export const OnConnectPage: Story = { args: { surface: "connect-page", howItWorks: false } };

/** The phone menu's item, with its sheet open from the bottom. */
export const PhoneSheet: StoryObj<typeof ConnectAgentSheetButton> = {
  render: () => <ConnectAgentSheetButton defaultOpen />,
  parameters: { viewport: { defaultViewport: "mobile1" } },
};
