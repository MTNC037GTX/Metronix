import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRM(value: number | string | null | undefined, signed = false): string {
  const num = Number(value ?? 0);
  const abs = Math.abs(num).toLocaleString('en-MY', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (num < 0) return `-RM ${abs}`;
  if (signed && num > 0) return `+RM ${abs}`;
  return `RM ${abs}`;
}

export function formatRMCompact(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? '-' : '';
  if (abs >= 1_000_000) return `${sign}RM ${(abs / 1_000_000).toFixed(1)}m`;
  if (abs >= 1_000) return `${sign}RM ${(abs / 1_000).toFixed(1)}k`;
  return `${sign}RM ${abs.toFixed(0)}`;
}
