"use client";

import { Input } from "@/components/ui/input";

/** The word a person types to confirm a destructive action. */
export const CONFIRM_WORD = "Delete";

export const confirmed = (value: string) => value.trim() === CONFIRM_WORD;

/** A text field that must hold CONFIRM_WORD before the dialog's action is enabled. */
export function ConfirmWord({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="grid gap-1.5 text-sm">
      <span>Type <span className="font-semibold">{CONFIRM_WORD}</span> to confirm</span>
      <Input value={value} onChange={(e) => onChange(e.target.value)} autoComplete="off" spellCheck={false} autoFocus placeholder={CONFIRM_WORD} />
    </label>
  );
}
