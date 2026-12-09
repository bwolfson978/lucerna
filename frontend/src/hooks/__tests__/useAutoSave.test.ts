import { describe, expect, it, vi } from "vitest";
import { ScenariosApiError } from "@/lib/api/scenarios";
import { sampleOptimizationResult } from "@/test/fixtures/optimization-result";
import { EMPTY_DRAFT } from "@/lib/scenario/draft";
import { sendSave, type SavePayload } from "../useAutoSave";

const payload: SavePayload = {
  input: sampleOptimizationResult.input,
  result: sampleOptimizationResult,
  draft: EMPTY_DRAFT,
};
const job = { seq: 1, id: "r_1", payload };

function api({ update }: { update?: () => Promise<unknown> } = {}) {
  return {
    save: vi.fn(async () => ({ id: "new", name: "Saved" })),
    update: vi.fn(update ?? (async () => ({ id: "row1", name: "Saved" }))),
  };
}

describe("sending one save", () => {
  it("creates the scenario's row when it has none", async () => {
    const a = api();
    await expect(sendSave(a, { job, rowId: null })).resolves.toBe("new");
    expect(a.update).not.toHaveBeenCalled();
  });

  it("overwrites the scenario's row", async () => {
    const a = api();
    await expect(sendSave(a, { job, rowId: "row1" })).resolves.toBe("row1");
    expect(a.update).toHaveBeenCalledWith("row1", payload.input, payload.result, payload.draft);
    expect(a.save).not.toHaveBeenCalled();
  });

  it("creates the row again when it was deleted elsewhere", async () => {
    const a = api({ update: () => Promise.reject(new ScenariosApiError(404, "Not Found")) });
    await expect(sendSave(a, { job, rowId: "row1" })).resolves.toBe("new");
  });

  it("fails on any other error, so the banner can offer Try again", async () => {
    const a = api({
      update: () => Promise.reject(new ScenariosApiError(503, "Service Unavailable")),
    });
    await expect(sendSave(a, { job, rowId: "row1" })).rejects.toThrow("503");
    expect(a.save).not.toHaveBeenCalled();
  });
});
