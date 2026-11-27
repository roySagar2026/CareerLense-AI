import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test/utils";
import ResetPassword from "./ResetPassword";

const resetPassword = vi.fn();
vi.mock("@/services/api", () => ({
  authApi: { resetPassword: (...a: unknown[]) => resetPassword(...a), forgotPassword: vi.fn() },
}));

describe("ResetPassword (OTP) page", () => {
  beforeEach(() => resetPassword.mockReset());

  it("rejects a code that is not 6 digits", async () => {
    renderWithProviders(<ResetPassword />);
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
    await userEvent.type(screen.getByLabelText("6-digit code"), "12ab");
    await userEvent.click(screen.getByRole("button", { name: /verify and update/i }));
    expect(await screen.findByText("Enter the 6-digit code from your email")).toBeInTheDocument();
    expect(resetPassword).not.toHaveBeenCalled();
  });

  it("submits email, code and new password", async () => {
    resetPassword.mockResolvedValue({ message: "ok" });
    renderWithProviders(<ResetPassword />);
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
    await userEvent.type(screen.getByLabelText("6-digit code"), "123456");
    await userEvent.type(screen.getByLabelText("New password"), "Brand-New-Pass-42");
    await userEvent.type(screen.getByLabelText("Confirm password"), "Brand-New-Pass-42");
    await userEvent.click(screen.getByRole("button", { name: /verify and update/i }));
    await waitFor(() =>
      expect(resetPassword).toHaveBeenCalledWith({
        email: "asha@example.com",
        otp: "123456",
        new_password: "Brand-New-Pass-42",
      }),
    );
  });
});
