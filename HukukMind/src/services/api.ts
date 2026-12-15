// ─── API Integration Layer — SSE Streaming + Backend CRUD ────────────────────
import type { Citation, SSEEvent, BackendSession, BackendMessage } from '@/types';

// Varsayılan olarak next.config.mjs'teki /api proxy'si kullanılır; böylece
// tarayıcı için her şey aynı origin'den gelir ve prod'da hardcoded
// http://localhost:8000 adresine düşülmez.
const API_BASE = process.env.NEXT_PUBLIC_API_URL || '/api';

const REQUEST_TIMEOUT_MS = 30_000;

// ─── Core Fetch Wrapper ──────────────────────────────────────────────────────

export class APIClientError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'APIClientError';
    this.status = status;
  }
}

/**
 * Backend hata gövdesinden kullanıcıya gösterilebilecek mesajı çıkarır.
 * Ham gövdeyi ekrana basmak iç hata detaylarını sızdırıyordu; artık yalnızca
 * backend'in bilinçli olarak döndüğü `detail` alanı kullanılıyor.
 */
async function readErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const data = await response.json();
    if (data && typeof data.detail === 'string') return data.detail;
  } catch {
    // JSON değilse yut — ham HTML/stack trace kullanıcıya gösterilmez.
  }
  return fallback;
}

function statusFallback(status: number): string {
  if (status === 429) return 'Çok fazla istek gönderildi. Lütfen biraz bekleyin.';
  if (status === 404) return 'Kayıt bulunamadı.';
  if (status === 422) return 'Gönderilen veri geçersiz.';
  if (status >= 500) return 'Sunucu şu anda yanıt veremiyor. Lütfen tekrar deneyin.';
  return 'İstek tamamlanamadı.';
}

async function apiClient<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
    });

    if (!response.ok) {
      throw new APIClientError(
        await readErrorMessage(response, statusFallback(response.status)),
        response.status
      );
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof APIClientError) throw error;

    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new APIClientError('İstek zaman aşımına uğradı. Lütfen tekrar deneyin.', 408);
    }

    throw new APIClientError('Sunucuya bağlanılamıyor. Lütfen bağlantınızı kontrol edin.', 0);
  } finally {
    clearTimeout(timeoutId);
  }
}

// ─── SSE Streaming Chat ──────────────────────────────────────────────────────

export interface StreamChatOptions {
  sessionId: string;
  userMessage: string;
  /** Oturumun ilk mesajıysa başlık; backend oturumu bu başlıkla oluşturur. */
  title?: string;
  /** "Durdur" butonu ve unmount temizliği için. */
  signal?: AbortSignal;
  onSources?: (citations: Citation[]) => void;
  onToken: (token: string) => void;
  onDone: (sessionId: string) => void;
  onError: (error: string) => void;
  /** Kullanıcı akışı durdurduğunda çağrılır (hata değildir). */
  onAborted?: () => void;
}

export async function streamChatMessage({
  sessionId,
  userMessage,
  title,
  signal,
  onSources,
  onToken,
  onDone,
  onError,
  onAborted,
}: StreamChatOptions): Promise<void> {
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;

  try {
    const response = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal,
      body: JSON.stringify({
        session_id: sessionId,
        user_message: userMessage,
        ...(title ? { title } : {}),
      }),
    });

    if (!response.ok) {
      onError(await readErrorMessage(response, statusFallback(response.status)));
      return;
    }

    if (!response.body) {
      onError('Sunucu stream desteği sağlamıyor.');
      return;
    }

    reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop() || ''; // tamamlanmamış satırı beklet

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith('data: ')) continue;

        const jsonStr = trimmed.slice(6);
        let event: SSEEvent;
        try {
          event = JSON.parse(jsonStr) as SSEEvent;
        } catch {
          console.warn('Bozuk SSE olayı atlandı:', jsonStr);
          continue;
        }

        switch (event.type) {
          case 'sources':
            onSources?.(event.citations);
            break;
          case 'token':
            onToken(event.token);
            break;
          case 'error':
            onError(event.error);
            return; // finally bloğu reader'ı kapatır
          case 'done':
            onDone(event.session_id || sessionId);
            return;
        }
      }
    }

    // `done` olayı gelmeden akış bittiyse yine de tamamlanmış say.
    onDone(sessionId);
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      onAborted?.();
      return;
    }
    onError(
      error instanceof Error && error.message
        ? 'Yanıt alınamadı. Sunucuya bağlanılamıyor olabilir.'
        : 'Beklenmeyen bir hata oluştu.'
    );
  } finally {
    // Erken `return` durumlarında da gövde stream'ini kapat — aksi halde
    // bağlantı açık kalıyordu.
    if (reader) {
      try {
        await reader.cancel();
      } catch {
        // Zaten kapanmışsa önemsiz.
      }
    }
  }
}

// ─── Session Management API ──────────────────────────────────────────────────

export async function fetchSessions(): Promise<BackendSession[]> {
  return apiClient<BackendSession[]>('/sessions');
}

export async function fetchSessionHistory(sessionId: string): Promise<BackendMessage[]> {
  return apiClient<BackendMessage[]>(`/sessions/${sessionId}/history`);
}

export async function deleteSessionAPI(sessionId: string): Promise<void> {
  await apiClient<{ status: string; session_id: string }>(`/sessions/${sessionId}`, {
    method: 'DELETE',
  });
}

export async function updateSessionTitleAPI(sessionId: string, title: string): Promise<void> {
  await apiClient(`/sessions/${sessionId}`, {
    method: 'PUT',
    body: JSON.stringify({ title }),
  });
}

// ─── Health Check ────────────────────────────────────────────────────────────

export async function checkHealth(): Promise<{
  status: string;
  chunks: number;
  database: string;
}> {
  return apiClient('/health');
}
