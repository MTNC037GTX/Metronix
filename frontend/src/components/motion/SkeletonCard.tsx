import React from 'react';
import { cn } from '@/lib/utils';

interface SkeletonCardProps {
  rows?: number;
  tall?: boolean;
  className?: string;
}

/**
 * Source 03 — Skeleton Card (#439):
 * Shimmer skeleton bones with aria-busy status for async loading views.
 */
export function SkeletonCard({ rows = 3, tall = false, className }: SkeletonCardProps) {
  return (
    <div
      className={cn('mx-card p-5 space-y-3', className)}
      aria-busy="true"
      role="status"
      aria-label="Loading financial data"
    >
      <div className="mx-skeleton-bone h-3.5 w-28" />
      <div className={cn('mx-skeleton-bone w-full', tall ? 'h-40' : 'h-8 w-44')} />
      <div className="space-y-2 pt-1">
        {Array.from({ length: rows }).map((_, i) => (
          <div
            key={i}
            className="mx-skeleton-bone h-3.5"
            style={{ width: `${92 - i * 14}%` }}
          />
        ))}
      </div>
    </div>
  );
}
