import { formatUsd } from "../utils/money";

export function RefundButton({ amount, onClick }: { amount: number; onClick: () => void }) {
  return <button onClick={onClick}>Refund {formatUsd(amount)}</button>;
}
