import React from 'react';
import { cn } from '@/lib/utils';

interface BorderGlowProps extends React.HTMLAttributes<HTMLDivElement> {
  rotating?: boolean;
  children: React.ReactNode;
}

/**
 * Standard Metronix card wrapper — renders a normal .mx-card (quiet static border at rest,
 * subtle hover glow on interaction).
 */
export function BorderGlow({ rotating: _rotating, className, children, ...rest }: BorderGlowProps) {
  return (
    <div className={cn('mx-card', className)} {...rest}>
      {children}
    </div>
  );
}
