'use client';
// ─── Citation Card Component ─────────────────────────────────────────────────
import React, { useState } from 'react';
import { BookOpen, ChevronDown, ExternalLink } from 'lucide-react';
import { cn, truncate } from '@/lib/utils';
import type { Citation } from '@/types';

interface CitationCardProps {
  citation: Citation;
  index: number;
}

export default function CitationCard({ citation, index }: CitationCardProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  return (
    <div
      className={cn(
        'group relative border rounded-lg overflow-hidden transition-all duration-300 shadow-sm',
        'bg-white dark:bg-slate-800/80',
        'border-amber-200 dark:border-amber-500/20',
        'hover:border-amber-400 dark:hover:border-amber-500/40'
      )}
    >
      {/* Gold accent left border */}
      <div className="absolute left-0 top-0 bottom-0 w-1 bg-amber-500 rounded-l-lg" />

      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full text-left p-3 pl-4 cursor-pointer"
        id={`citation-toggle-${index}`}
      >
        <div className="flex items-start gap-3">
          <div className="flex-shrink-0 mt-0.5">
            <div className="w-7 h-7 rounded-md bg-amber-100 dark:bg-amber-500/10 flex items-center justify-center">
              <BookOpen className="w-3.5 h-3.5 text-amber-700 dark:text-amber-400" />
            </div>
          </div>

          <div className="flex-1 min-w-0">
            <p className="text-xs font-medium text-amber-700 dark:text-amber-400 uppercase tracking-wider mb-0.5">
              Kaynak {index + 1}
            </p>
            <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100 leading-tight">
              {citation.law_article_ref}
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{citation.article_title}</p>
          </div>

          <ChevronDown
            className={cn(
              'w-4 h-4 text-slate-400 dark:text-slate-500 transition-transform duration-200 flex-shrink-0 mt-1',
              isExpanded && 'rotate-180'
            )}
          />
        </div>
      </button>

      {/* Expandable content */}
      <div
        className={cn(
          'overflow-hidden transition-all duration-300',
          isExpanded ? 'max-h-96 opacity-100' : 'max-h-0 opacity-0'
        )}
      >
        <div className="px-4 pb-3 pl-[3.25rem]">
          <div className="border-t border-slate-100 dark:border-slate-700/50 pt-2">
            <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-wrap">
              {citation.article_text}
            </p>

            {citation.source_url && (
              <a
                href={citation.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 mt-2 text-xs text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 transition-colors"
                id={`citation-link-${index}`}
              >
                <ExternalLink className="w-3 h-3" />
                Tam Mevzuat Metnini Görüntüle
              </a>
            )}
          </div>
        </div>
      </div>

      {/* Preview when collapsed */}
      {!isExpanded && (
        <div className="px-4 pb-2.5 pl-[3.25rem]">
          <p className="text-xs text-slate-500 dark:text-slate-500 leading-relaxed">
            {truncate(citation.article_text, 100)}
          </p>
        </div>
      )}
    </div>
  );
}
