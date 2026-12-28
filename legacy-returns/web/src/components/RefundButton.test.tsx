import { render, screen } from "@testing-library/react";
import { RefundButton } from "./RefundButton";

test("shows the amount", () => {
  render(<RefundButton amount={20} onClick={() => {}} />);
  expect(screen.getByText("Refund USD 20.00")).toBeTruthy();
});
