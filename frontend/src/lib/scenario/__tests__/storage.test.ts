import { afterEach, describe, expect, it, vi } from "vitest";
import {
  SESSION_KEYS,
  readPanelChoice,
  readSession,
  removeSession,
  writePanelChoice,
  writeSession,
} from "../storage";

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
  localStorage.clear();
});

describe("session storage", () => {
  it("reads back what it wrote, as JSON", () => {
    writeSession("k", { a: [1, 2] });
    expect(readSession("k")).toEqual({ a: [1, 2] });
    expect(sessionStorage.getItem("k")).toBe('{"a":[1,2]}');
  });

  it("reads null for a missing key or a value that isn't JSON", () => {
    expect(readSession("missing")).toBeNull();
    sessionStorage.setItem("bad", "{not json");
    expect(readSession("bad")).toBeNull();
  });

  it("removes a key", () => {
    writeSession("k", 1);
    removeSession("k");
    expect(sessionStorage.getItem("k")).toBeNull();
  });

  it("keeps going when storage is unavailable (private mode, quota)", () => {
    const fail = () => {
      throw new Error("unavailable");
    };
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(fail);
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(fail);
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(fail);
    expect(() => writeSession("k", 1)).not.toThrow();
    expect(readSession("k")).toBeNull();
    expect(() => removeSession("k")).not.toThrow();
    expect(() => writePanelChoice(true)).not.toThrow();
    expect(readPanelChoice()).toBeNull();
  });

  it("keeps the calculator's and the demo's keys apart", () => {
    const calculator = Object.values(SESSION_KEYS.calculator);
    const demo = Object.values(SESSION_KEYS.demo);
    expect(new Set([...calculator, ...demo]).size).toBe(calculator.length + demo.length);
  });
});

describe("the panel choice", () => {
  it("is unknown until the visitor chooses", () => {
    expect(readPanelChoice()).toBeNull();
  });

  it("remembers open and closed", () => {
    writePanelChoice(false);
    expect(readPanelChoice()).toBe(false);
    writePanelChoice(true);
    expect(readPanelChoice()).toBe(true);
  });

  it("ignores a value it didn't write", () => {
    localStorage.setItem("lucerna:scenario-panel:v1", "sideways");
    expect(readPanelChoice()).toBeNull();
  });
});
