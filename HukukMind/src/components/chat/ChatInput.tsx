'use client';
// ─── Chat Input Component ────────────────────────────────────────────────────
import React, { useState, useRef, useEffect } from 'react';
import { SendHorizonal, Square } from 'lucide-react';
import { cn } from '@/lib/utils';
import { useChatStore } from '@/store/chatStore';

export default function ChatInput() {
  const [message, setMessage] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  // Selector'sız `useChatStore()` store'daki HER değişiklikte (streaming'de
  // her token) bu bileşeni yeniden render ediyordu.
  const sendMessage = useChatStore((s) => s.sendMessage);
  const stopStreaming = useChatStore((s) => s.stopStreaming);
  const isLoading = useChatStore((s) => s.isLoading);
  const isStreaming = useChatStore((s) => s.isStreaming);

  // Auto-resize textarea
  useEffect(() => {
    const textarea = textareaRef.current;
    if (textarea) {
      textarea.style.height = 'auto';
      const scrollHeight = textarea.scrollHeight;
      const maxHeight = 120; // ~4 lines
      textarea.style.height = `${Math.min(scrollHeight, maxHeight)}px`;
    }
  }, [message]);

  const handleSubmit = async () => {
    const trimmed = message.trim();
    if (!trimmed || isLoading) return;

    setMessage('');
    await sendMessage(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="px-4 pb-3 pt-2">
      <div
        className={cn(
          'relative flex items-end gap-2 rounded-xl border transition-all duration-200',
          'bg-white dark:bg-slate-800/60 border-slate-200 dark:border-slate-700/80 shadow-sm',
          'focus-within:border-amber-600/50 dark:focus-within:border-amber-500/50 focus-within:shadow-md focus-within:shadow-amber-500/5',
          'hover:border-slate-300 dark:hover:border-slate-600/80'
        )}
      >
        <textarea
          ref={textareaRef}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Hukuki sorunuzu buraya yazın..."
          rows={1}
          disabled={isLoading}
          className={cn(
            'flex-1 resize-none bg-transparent px-4 py-3 text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500',
            'outline-none focus:outline-none',
            'disabled:opacity-50 disabled:cursor-not-allowed',
            'scrollbar-thin'
          )}
          id="chat-input"
        />

        {isStreaming ? (
          // Akış sürerken gönder butonu yerine "Durdur": eskiden yanıtı
          // kesmenin hiçbir yolu yoktu, backend asılırsa UI sonsuza kadar bekliyordu.
          <button
            type="button"
            onClick={stopStreaming}
            className="flex-shrink-0 m-1.5 p-2 rounded-lg transition-all duration-200 cursor-pointer bg-slate-200 hover:bg-slate-300 dark:bg-slate-700 dark:hover:bg-slate-600 text-slate-700 dark:text-slate-200"
            id="stop-button"
            aria-label="Yanıtı durdur"
            title="Yanıtı durdur"
          >
            <Square className="w-4 h-4 fill-current" />
          </button>
        ) : (
          <button
            type="button"
            onClick={handleSubmit}
            disabled={!message.trim() || isLoading}
            className={cn(
              'flex-shrink-0 m-1.5 p-2 rounded-lg transition-all duration-200 cursor-pointer',
              message.trim() && !isLoading
                ? 'bg-amber-600 hover:bg-amber-700 dark:bg-amber-600 dark:hover:bg-amber-500 text-white shadow-md shadow-amber-600/20'
                : 'bg-slate-100 dark:bg-slate-700/50 text-slate-400 dark:text-slate-500 cursor-not-allowed'
            )}
            id="send-button"
            aria-label="Mesaj gönder"
          >
            <SendHorizonal className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Legal Disclaimer */}
      <div className="flex items-center justify-center mt-2 pb-1">
        <p className="text-[11px] text-slate-500 dark:text-slate-500 text-center leading-tight">
          <span className="text-slate-400 dark:text-slate-600">⚖️</span>{' '}
          Bu bir yapay zeka asistanıdır, kesin hukuki tavsiye yerine geçmez.
        </p>
      </div>
    </div>
  );
}
