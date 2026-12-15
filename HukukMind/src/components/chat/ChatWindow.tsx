'use client';
// ─── Chat Window Component ───────────────────────────────────────────────────
import React from 'react';
import { useChatStore } from '@/store/chatStore';
import ScrollArea from '@/components/ui/ScrollArea';
import MessageBubble from '@/components/chat/MessageBubble';
import ChatInput from '@/components/chat/ChatInput';
import TypingIndicator from '@/components/chat/TypingIndicator';
import WelcomeScreen from '@/components/chat/WelcomeScreen';
import { AlertCircle, X } from 'lucide-react';
import type { Message } from '@/types';

const EMPTY_MESSAGES: Message[] = [];

export default function ChatWindow() {
  // Selector'lar: eskiden `useChatStore()` selector'sız kullanıldığı için
  // store'daki her değişiklik (streaming'de her token) tüm ağacı yeniden
  // render ediyordu.
  const session = useChatStore((s) =>
    s.sessions.find((item) => item.id === s.activeSessionId)
  );
  const isLoading = useChatStore((s) => s.isLoading);
  const isStreaming = useChatStore((s) => s.isStreaming);
  const error = useChatStore((s) => s.error);
  const clearError = useChatStore((s) => s.clearError);

  const messages = session?.messages ?? EMPTY_MESSAGES;
  const hasMessages = messages.length > 0;
  // Streaming sırasında otomatik kaydırma için son mesajın uzunluğu yeterli.
  const lastMessageContent = hasMessages ? messages[messages.length - 1].content : '';

  return (
    <div className="flex-1 flex flex-col h-full min-w-0 bg-slate-50 dark:bg-slate-950">
      {/* Header bar */}
      <div className="flex-shrink-0 h-14 border-b border-slate-200 dark:border-slate-800 flex items-center px-4 md:px-6 bg-white/80 dark:bg-[#0f172a]/80 backdrop-blur-sm z-20">
        <div className="flex-1 min-w-0">
          {session ? (
            <div>
              <h2 className="text-sm font-medium text-slate-900 dark:text-slate-200 truncate">
                {session.title}
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-500 capitalize">
                {session.category === 'criminal' ? 'Ceza' : session.category === 'civil' ? 'Medeni' : session.category === 'commercial' ? 'Ticaret' : session.category === 'labor' ? 'İş' : session.category === 'constitutional' ? 'Anayasa' : 'Genel'} Hukuku
              </p>
            </div>
          ) : (
            <h2 className="text-sm font-medium text-slate-500 dark:text-slate-400">
              Başlamak için yeni bir danışmanlık oluşturun
            </h2>
          )}
        </div>
      </div>

      {/* Error banner */}
      {error && (
        <div className="flex-shrink-0 mx-4 mt-3 p-3 bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 rounded-lg flex items-start gap-3">
          <AlertCircle className="w-4 h-4 text-red-600 dark:text-red-400 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="text-xs text-red-800 dark:text-red-300">{error}</p>
          </div>
          <button
            onClick={clearError}
            className="text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-300 transition-colors cursor-pointer"
            aria-label="Hatayı kapat"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Messages area */}
      {hasMessages ? (
        <ScrollArea
          className="flex-1 py-4"
          autoScrollToBottom
          dependency={`${messages.length}-${lastMessageContent.length}`}
        >
          <div className="max-w-3xl mx-auto space-y-6">
            {messages.map((msg) => (
              <MessageBubble key={msg.id} message={msg} />
            ))}

            {isLoading && !isStreaming && <TypingIndicator />}
          </div>
        </ScrollArea>
      ) : (
        <WelcomeScreen />
      )}

      {/* Input area */}
      <div className="flex-shrink-0 border-t border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-[#0f172a]/80 backdrop-blur-sm z-20">
        <div className="max-w-3xl mx-auto">
          <ChatInput />
        </div>
      </div>
    </div>
  );
}
