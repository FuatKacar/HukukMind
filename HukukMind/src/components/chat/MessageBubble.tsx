'use client';
// ─── Message Bubble Component ────────────────────────────────────────────────
import React from 'react';
import { Scale, User } from 'lucide-react';
import { cn, formatTime } from '@/lib/utils';
import type { Message } from '@/types';
import Markdown from '@/components/ui/Markdown';
import CitationCard from '@/components/legal/CitationCard';

interface MessageBubbleProps {
  message: Message;
}

// React.memo: streaming sırasında yalnızca son mesaj değişiyor, ama memo
// olmadan her token'da listedeki TÜM balonlar (ve markdown parse'ları)
// yeniden çalışıyordu.
function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.role === 'user';

  return (
    <div
      className={cn(
        'flex items-start gap-3 px-4 md:px-0 animate-in',
        isUser ? 'flex-row-reverse' : 'flex-row'
      )}
      id={`message-${message.id}`}
    >
      {/* Avatar */}
      <div
        className={cn(
          'flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center border',
          isUser
            ? 'bg-[#0f172a] border-slate-700 dark:bg-amber-600/20 dark:border-amber-500/30'
            : 'bg-white dark:bg-slate-700/80 border-slate-200 dark:border-slate-600/50 shadow-sm dark:shadow-none'
        )}
      >
        {isUser ? (
          <User className="w-4 h-4 text-white dark:text-amber-400" />
        ) : (
          <Scale className="w-4 h-4 text-amber-600 dark:text-amber-500" />
        )}
      </div>

      {/* Message content */}
      <div
        className={cn(
          'flex flex-col max-w-[75%] md:max-w-[70%]',
          isUser ? 'items-end' : 'items-start'
        )}
      >
        {/* Bubble */}
        <div
          className={cn(
            'rounded-2xl px-4 py-3 transition-colors shadow-sm dark:shadow-none',
            isUser
              ? 'bg-[#1e293b] border border-slate-700 dark:bg-amber-600/15 dark:border-amber-500/20 rounded-tr-md text-white dark:text-slate-100'
              : 'bg-white dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50 rounded-tl-md text-slate-900 dark:text-slate-100'
          )}
        >
          {isUser ? (
            <p className="text-sm leading-relaxed whitespace-pre-wrap">
              {message.content}
            </p>
          ) : (
            <>
              <Markdown content={message.content} />
              {message.isStreaming && (
                <span className="inline-block w-2 h-4 bg-amber-500 dark:bg-amber-400 animate-pulse-glow ml-0.5 rounded-sm align-text-bottom" />
              )}
            </>
          )}
        </div>

        {/* Citations */}
        {!isUser && message.citations && message.citations.length > 0 && (
          <div className="mt-2 space-y-2 w-full">
            {message.citations.map((citation, index) => (
              <CitationCard key={index} citation={citation} index={index} />
            ))}
          </div>
        )}

        {/* Timestamp */}
        <p
          className={cn(
            'text-[10px] text-slate-400 dark:text-slate-500 mt-1 px-1',
            isUser ? 'text-right' : 'text-left'
          )}
        >
          {formatTime(message.timestamp)}
        </p>
      </div>
    </div>
  );
}

export default React.memo(MessageBubble);
