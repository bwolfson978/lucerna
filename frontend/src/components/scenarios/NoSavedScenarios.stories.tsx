import type { Meta, StoryObj } from "@storybook/react";
import { NoSavedScenarios } from "./NoSavedScenarios";

const meta: Meta<typeof NoSavedScenarios> = {
  title: "Scenarios/NoSavedScenarios",
  component: NoSavedScenarios,
  parameters: {
    layout: "padded",
  },
};

export default meta;
type Story = StoryObj<typeof NoSavedScenarios>;

/** My scenarios, signed in, before anything is saved. */
export const Default: Story = {};
