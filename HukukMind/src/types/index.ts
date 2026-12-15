// ─── HukukMind Type Definitions ──────────────────────────────────────────────

export type MessageRole = 'user' | 'assistant';

export type CaseCategory =
  | 'criminal'
  | 'civil'
  | 'commercial'
  | 'labor'
  | 'constitutional'
  | 'general';

export interface Citation {
  law_article_ref: string;
  article_title: string;
  article_text: string;
  source_url?: string | null;
}

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  timestamp: string;
  citations?: Citation[];
  isStreaming?: boolean;
}

export interface ChatSession {
  id: string;
  title: string;
  category: CaseCategory;
  messages: Message[];
  createdAt: string;
  updatedAt: string;
}

// ─── SSE Streaming Types ─────────────────────────────────────────────────────
// Backend her olayı `type` alanıyla gönderir:
//   sources → yanıttan önce gelen atıf kartları
//   token   → yanıt parçası
//   done    → akış tamamlandı
//   error   → akış hatayla bitti

export interface SSESourcesEvent {
  type: 'sources';
  citations: Citation[];
}

export interface SSETokenEvent {
  type: 'token';
  token: string;
  done: false;
}

export interface SSEDoneEvent {
  type: 'done';
  token: '';
  done: true;
  session_id?: string;
}

export interface SSEErrorEvent {
  type: 'error';
  error: string;
  done: true;
}

export type SSEEvent = SSESourcesEvent | SSETokenEvent | SSEDoneEvent | SSEErrorEvent;

// ─── Backend API Types ───────────────────────────────────────────────────────

export interface BackendSession {
  session_id: string;
  title: string | null;
  created_at: string;
  last_active: string;
}

// LangChain mesaj tipleri: human | ai | system | tool.
// Eskiden yalnızca human|ai bekleniyordu; system/tool mesajları tipi bozuyordu.
export type BackendMessageType = 'human' | 'ai' | 'system' | 'tool';

export interface BackendMessage {
  type: BackendMessageType;
  content: string;
  citations?: Citation[];
}

export interface APIError {
  message: string;
  status: number;
}
