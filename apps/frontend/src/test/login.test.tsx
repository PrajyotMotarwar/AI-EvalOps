import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LoginPage from "@/app/login/page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("LoginPage", () => {
  it("renders sign in and create account tabs", () => {
    render(<LoginPage />);
    expect(screen.getByText("AI EvalOps")).toBeInTheDocument();
    expect(screen.getAllByText("Sign In").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Create Account")).toBeInTheDocument();
  });
});
