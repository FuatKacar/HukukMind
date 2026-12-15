'use client';
// ─── Scroll Area Component ───────────────────────────────────────────────────
import React, { useRef, useEffect } from 'react';
import { cn } from '@/lib/utils';

interface ScrollAreaProps {
  children: React.ReactNode;
  className?: string;
  autoScrollToBottom?: boolean;
  dependency?: unknown;
}

export default function ScrollArea({
  children,
  className,
  autoScrollToBottom = false,
  dependency,
}: ScrollAreaProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (autoScrollToBottom && scrollRef.current) {
      scrollRef.current.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: 'instant',
      });
    }
  }, [autoScrollToBottom, dependency]);

  return (
    <div
      ref={scrollRef}
      className={cn(
        // `scrollbar-thin` globals.css içinde elle tanımlı; tailwind-scrollbar
        // plugin'i kurulu olmadığı için scrollbar-thumb-* sınıfları no-op'tu, kaldırıldı.
        'overflow-y-auto scrollbar-thin',
        className
      )}
    >
      {children}
    </div>
  );
}
