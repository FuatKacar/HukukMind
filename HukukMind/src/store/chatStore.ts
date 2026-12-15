'use client';
// ─── Zustand Chat Store — SSE Streaming + Backend Integration ────────────────
import { create } from 'zustand';
import type { ChatSession, Citation, Message, CaseCategory } from '@/types';
import { generateId, generateUUID, generateSessionTitle } from '@/lib/utils';
import {
  streamChatMessage,
  fetchSessions,
  fetchSessionHistory,
  deleteSessionAPI,
  APIClientError,
} from '@/services/api';

// ─── Store Interface ─────────────────────────────────────────────────────────

interface ChatStore {
  // State
  sessions: ChatSession[];
  activeSessionId: string | null;
  isSidebarOpen: boolean;
  isLoading: boolean;
  isStreaming: boolean;
  error: string | null;
  initialized: boolean;

  // Computed
  activeSession: () => ChatSession | undefined;

  // Actions
  createSession: (category?: CaseCategory) => string;
  deleteSession: (id: string) => void;
  setActiveSession: (id: string) => void;
  sendMessage: (content: string) => Promise<void>;
  stopStreaming: () => void;
  loadSessions: () => Promise<void>;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  clearError: () => void;
}

/** Aktif akışın AbortController'ı — store state'inde tutulmasına gerek yok. */
let activeStreamController: AbortController | null = null;

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof APIClientError) return error.message;
  return fallback;
}

/** Belirli bir oturumun mesajlarını güvenle güncelleyen yardımcı. */
function updateMessages(
  sessions: ChatSession[],
  sessionId: string,
  updater: (messages: Message[]) => Message[]
): ChatSession[] {
  return sessions.map((s) => (s.id === sessionId ? { ...s, messages: updater(s.messages) } : s));
}

// ─── Store Implementation ────────────────────────────────────────────────────

export const useChatStore = create<ChatStore>((set, get) => ({
  sessions: [],
  activeSessionId: null,
  isSidebarOpen: false,
  isLoading: false,
  isStreaming: false,
  error: null,
  initialized: false,

  activeSession: () => {
    const { sessions, activeSessionId } = get();
    return sessions.find((s) => s.id === activeSessionId);
  },

  // Backend'den oturumları yükle
  loadSessions: async () => {
    try {
      const backendSessions = await fetchSessions();

      const sessions: ChatSession[] = backendSessions.map((s) => ({
        id: s.session_id,
        title: s.title || 'Yeni Danışmanlık',
        category: 'general' as CaseCategory,
        messages: [],
        createdAt: s.created_at,
        updatedAt: s.last_active,
      }));

      set({ sessions, initialized: true, error: null });
    } catch (error) {
      // Hata artık sessizce yutulmuyor: backend kapalıyken kullanıcı boş
      // listeyi "veri yok" sanıyordu.
      set({
        sessions: [],
        initialized: true,
        error: errorMessage(error, 'Danışmanlıklar yüklenemedi.'),
      });
    }
  },

  createSession: (category = 'general') => {
    const newSession: ChatSession = {
      id: generateUUID(),
      title: 'Yeni Danışmanlık',
      category,
      messages: [],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    set((state) => ({
      sessions: [newSession, ...state.sessions],
      activeSessionId: newSession.id,
      isSidebarOpen: false,
    }));

    return newSession.id;
  },

  deleteSession: (id) => {
    deleteSessionAPI(id).catch(() => {
      // En iyi çaba: sunucuda silinemese de yerelden kaldırıyoruz.
    });

    set((state) => {
      const filtered = state.sessions.filter((s) => s.id !== id);
      return {
        sessions: filtered,
        activeSessionId:
          state.activeSessionId === id ? (filtered[0]?.id ?? null) : state.activeSessionId,
      };
    });
  },

  setActiveSession: (id) => {
    set({ activeSessionId: id, isSidebarOpen: false });

    const session = get().sessions.find((s) => s.id === id);
    if (!session || session.messages.length > 0) return;

    fetchSessionHistory(id)
      .then((history) => {
        if (history.length === 0) return;

        const messages: Message[] = history
          // Backend system/tool mesajı da dönebilir; sohbette gösterilmez.
          .filter((msg) => msg.type === 'human' || msg.type === 'ai')
          .map((msg, i) => ({
            id: `${id}-hist-${i}`,
            role: msg.type === 'human' ? 'user' : 'assistant',
            content: msg.content,
            citations: msg.type === 'ai' ? msg.citations : undefined,
            timestamp: new Date().toISOString(),
          }));

        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === id && s.messages.length === 0 ? { ...s, messages } : s
          ),
        }));
      })
      .catch((error) => {
        set({ error: errorMessage(error, 'Geçmiş yüklenemedi.') });
      });
  },

  // SSE ile mesaj gönder
  sendMessage: async (content) => {
    const { activeSessionId, createSession } = get();
    const sessionId = activeSessionId ?? createSession();

    const userMessage: Message = {
      id: generateId(),
      role: 'user',
      content,
      timestamp: new Date().toISOString(),
    };

    const assistantMessageId = generateId();
    const assistantMessage: Message = {
      id: assistantMessageId,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
      isStreaming: true,
    };

    // Başlık hesaplaması set() dışında: updater saf kalmalı (StrictMode'da
    // iki kez çalışıyor ve eskiden içeriden API isteği atılıyordu).
    const session = get().sessions.find((s) => s.id === sessionId);
    const isFirstMessage = !session || session.messages.length === 0;
    const newTitle = isFirstMessage ? generateSessionTitle(content) : session?.title;

    set((state) => ({
      isLoading: true,
      isStreaming: true,
      error: null,
      sessions: state.sessions.map((s) =>
        s.id === sessionId
          ? {
              ...s,
              title: newTitle ?? s.title,
              messages: [...s.messages, userMessage, assistantMessage],
              updatedAt: new Date().toISOString(),
            }
          : s
      ),
    }));

    const controller = new AbortController();
    activeStreamController = controller;

    const finishStreaming = (extra: Partial<ChatStore> = {}) =>
      set((state) => ({
        isLoading: false,
        isStreaming: false,
        ...extra,
        sessions: updateMessages(state.sessions, sessionId, (messages) =>
          messages.map((msg) =>
            msg.id === assistantMessageId ? { ...msg, isStreaming: false } : msg
          )
        ),
      }));

    await streamChatMessage({
      sessionId,
      userMessage: content,
      // Başlık artık /chat isteğiyle birlikte gidiyor: ayrı PUT isteği
      // oturum satırı henüz yokken 404 alıyor ve başlıklar kaybediliyordu.
      title: isFirstMessage ? newTitle : undefined,

      signal: controller.signal,

      onSources: (citations: Citation[]) => {
        set((state) => ({
          sessions: updateMessages(state.sessions, sessionId, (messages) =>
            messages.map((msg) => (msg.id === assistantMessageId ? { ...msg, citations } : msg))
          ),
        }));
      },

      onToken: (token: string) => {
        set((state) => ({
          sessions: updateMessages(state.sessions, sessionId, (messages) =>
            messages.map((msg) =>
              msg.id === assistantMessageId ? { ...msg, content: msg.content + token } : msg
            )
          ),
        }));
      },

      onDone: () => finishStreaming(),

      onAborted: () => {
        // Kullanıcı durdurdu: o ana kadar gelen metni koru, imleci kapat.
        finishStreaming();
      },

      onError: (errorMsg: string) => {
        set((state) => ({
          isLoading: false,
          isStreaming: false,
          error: errorMsg,
          sessions: updateMessages(state.sessions, sessionId, (messages) =>
            messages
              // Hiç içerik gelmediyse boş balonu kaldır...
              .filter((msg) => !(msg.id === assistantMessageId && msg.content === ''))
              // ...kısmen dolmuşsa akışı kapat (eskiden imleç sonsuza kadar yanıp sönüyordu).
              .map((msg) =>
                msg.id === assistantMessageId ? { ...msg, isStreaming: false } : msg
              )
          ),
        }));
      },
    });

    if (activeStreamController === controller) {
      activeStreamController = null;
    }
  },

  stopStreaming: () => {
    activeStreamController?.abort();
    activeStreamController = null;
  },

  toggleSidebar: () => set((state) => ({ isSidebarOpen: !state.isSidebarOpen })),

  setSidebarOpen: (open) => set({ isSidebarOpen: open }),

  clearError: () => set({ error: null }),
}));
