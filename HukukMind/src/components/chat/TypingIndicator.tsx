'use client';
// ─── Typing Indicator Component ──────────────────────────────────────────────
import React from 'react';
import { Scale } from 'lucide-react';

export default function TypingIndicator() {
  return (
    <div className="flex items-start gap-3 px-4 md:px-0">
      {/* Bot avatar */}
      <div className="flex-shrink-0 w-8 h-8 rounded-lg bg-slate-700/80 border border-slate-600/50 flex items-center justify-center">
        <Scale className="w-4 h-4 text-amber-500" />
      </div>

      {/* Typing bubble */}
      <div className="bg-slate-800/60 border border-slate-700/50 rounded-2xl rounded-tl-md px-4 py-3">
        <div className="flex items-center gap-1.5">
          <span
            className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"
            style={{ animationDelay: '0ms', animationDuration: '1.2s' }}
          />
          <span
            className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"
            style={{ animationDelay: '200ms', animationDuration: '1.2s' }}
          />
          <span
            className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"
            style={{ animationDelay: '400ms', animationDuration: '1.2s' }}
          />
        </div>
      </div>
    </div>
  );
}
