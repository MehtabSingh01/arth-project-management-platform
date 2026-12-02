import { describe, expect, it } from "vitest";
import { validate, validators } from "./validators";

describe("validators", () => {
  it("validates email", () => {
    expect(validators.email("a@b.co")).toBe("");
    expect(validators.email("nope")).not.toBe("");
    expect(validators.email("")).not.toBe("");
  });
  it("validates password strength", () => {
    expect(validators.password("short1")).not.toBe("");
    expect(validators.password("lettersonly")).not.toBe("");
    expect(validators.password("Passw0rdX")).toBe("");
  });
  it("validate() returns first error per field", () => {
    const e = validate({ name: " " }, { name: [validators.required("Name"), validators.length("Name", 2, 5)] });
    expect(e.name).toBe("Name is required");
  });
});
