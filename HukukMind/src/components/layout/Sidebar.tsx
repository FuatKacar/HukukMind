'use client';
// ─── Kenar Çubuğu Bileşeni ──────────────────────────────────────────────────
import React, { useEffect, useMemo } from 'react';
import {
  Plus,
  Scale,
  MessageSquare,
  Trash2,
  Gavel,
  Briefcase,
  Users,
  Building2,
  Scroll,
  X,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { useChatStore } from '@/store/chatStore';
import type { CaseCategory, ChatSession } from '@/types';
import Button from '@/components/ui/Button';
import ScrollArea from '@/components/ui/ScrollArea';
import { ThemeToggle } from '@/components/ui/ThemeToggle';

// ─── Kategori Yapılandırması ─────────────────────────────────────────────────

const categoryConfig: Record<CaseCategory, { label: string; icon: React.ElementType }> = {
  criminal: { label: 'Ceza', icon: Gavel },
  civil: { label: 'Medeni', icon: Scale },
  commercial: { label: 'Ticaret', icon: Briefcase },
  labor: { label: 'İş', icon: Users },
  constitutional: { label: 'Anayasa', icon: Building2 },
  general: { label: 'Genel', icon: Scroll },
};

// ─── Oturum Öğesi ────────────────────────────────────────────────────────────

function SessionItem({
  session,
  isActive,
  onSelect,
  onDelete,
}: {
  session: ChatSession;
  isActive: boolean;
  onSelect: () => void;
  onDelete: () => void;
}) {
  // Satır bir <div onClick> değil gerçek <button> — klavye ile erişilebilir.
  // Silme butonu iç içe geçmesin diye kardeş eleman olarak duruyor.
  return (
    <div
      className={cn(
        'group relative flex items-center rounded-lg transition-all duration-150',
        isActive
          ? 'bg-slate-200 dark:bg-slate-800/60 border-l-2 border-amber-600 dark:border-amber-500'
          : 'hover:bg-slate-100 dark:hover:bg-slate-800/30 border-l-2 border-transparent'
      )}
      id={`session-${session.id}`}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-current={isActive ? 'page' : undefined}
        className="flex flex-1 min-w-0 items-center gap-2.5 px-3 py-2 text-left cursor-pointer"
      >
        <MessageSquare
          className={cn(
            'w-3.5 h-3.5 flex-shrink-0',
            isActive ? 'text-amber-600 dark:text-amber-500' : 'text-slate-500 dark:text-slate-500'
          )}
        />
        <span
          className={cn(
            'text-sm truncate',
            isActive ? 'text-slate-900 dark:text-slate-100 font-medium' : 'text-slate-600 dark:text-slate-400'
          )}
        >
          {session.title}
        </span>
      </button>
      <button
        type="button"
        onClick={onDelete}
        className="mr-2 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 p-1 rounded hover:bg-red-100 dark:hover:bg-red-500/10 text-slate-500 hover:text-red-600 dark:hover:text-red-400 transition-all cursor-pointer"
        aria-label={`${session.title} sil`}
      >
        <Trash2 className="w-3 h-3" />
      </button>
    </div>
  );
}

// ─── Ana Kenar Çubuğu ────────────────────────────────────────────────────────

export default function Sidebar() {
  // Alan bazlı selector'lar — streaming'de her token'da yeniden render olmasın.
  const sessions = useChatStore((s) => s.sessions);
  const activeSessionId = useChatStore((s) => s.activeSessionId);
  const isSidebarOpen = useChatStore((s) => s.isSidebarOpen);
  const createSession = useChatStore((s) => s.createSession);
  const deleteSession = useChatStore((s) => s.deleteSession);
  const setActiveSession = useChatStore((s) => s.setActiveSession);
  const setSidebarOpen = useChatStore((s) => s.setSidebarOpen);
  const loadSessions = useChatStore((s) => s.loadSessions);
  const initialized = useChatStore((s) => s.initialized);

  // Load sessions from backend on mount
  useEffect(() => {
    if (!initialized) {
      loadSessions();
    }
  }, [initialized, loadSessions]);

  // Oturumları kategoriye göre grupla
  const groupedSessions = useMemo(() => {
    const groups: Partial<Record<CaseCategory, ChatSession[]>> = {};
    sessions.forEach((session) => {
      if (!groups[session.category]) {
        groups[session.category] = [];
      }
      groups[session.category]!.push(session);
    });
    return groups;
  }, [sessions]);

  return (
    <>
      {/* Mobil overlay */}
      {isSidebarOpen && (
        <div
          className="fixed inset-0 bg-black/40 dark:bg-black/60 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Kenar çubuğu paneli */}
      <aside
        className={cn(
          'fixed lg:relative inset-y-0 left-0 z-50 w-80 flex flex-col bg-white dark:bg-[#0f172a] border-r border-slate-200 dark:border-slate-800 transition-transform duration-300 lg:translate-x-0',
          isSidebarOpen ? 'translate-x-0' : '-translate-x-full'
        )}
        id="sidebar"
      >
        {/* Başlık */}
        <div className="flex-shrink-0 h-14 flex items-center justify-between px-4 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-500/10 to-amber-600/5 dark:from-amber-500/20 dark:to-amber-600/10 border border-amber-500/30 dark:border-amber-500/20 flex items-center justify-center">
              <Scale className="w-4 h-4 text-amber-600 dark:text-amber-500" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-slate-900 dark:text-slate-100 tracking-tight">
                Hukuk<span className="text-amber-600 dark:text-amber-500">Mind</span>
              </h1>
              <p className="text-[10px] text-slate-500 dark:text-slate-500 -mt-0.5">YZ Hukuk Asistanı</p>
            </div>
          </div>
          
          <div className="flex items-center gap-1">
            <div className="hidden lg:block">
              <ThemeToggle />
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="lg:hidden p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800/50 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 transition-colors cursor-pointer"
              aria-label="Kenar çubuğunu kapat"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Yeni Danışmanlık butonu */}
        <div className="flex-shrink-0 p-3">
          <Button
            variant="primary"
            size="md"
            icon={<Plus className="w-4 h-4" />}
            onClick={() => createSession()}
            className="w-full"
            id="new-case-btn"
          >
            Yeni Danışmanlık
          </Button>
        </div>

        {/* Sohbet Geçmişi */}
        <ScrollArea className="flex-1 px-3 pb-2">
          {Object.entries(groupedSessions).map(([category, categorySessions]) => {
            const config = categoryConfig[category as CaseCategory];
            const CategoryIcon = config.icon;

            return (
              <div key={category} className="mb-3">
                <div className="flex items-center gap-2 px-2 py-1.5">
                  <CategoryIcon className="w-3 h-3 text-slate-500 dark:text-slate-500" />
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-500 uppercase tracking-wider">
                    {config.label}
                  </span>
                  <span className="text-[10px] text-slate-600 dark:text-slate-400 bg-slate-100 dark:bg-slate-800/50 px-1.5 py-0.5 rounded-full">
                    {categorySessions!.length}
                  </span>
                </div>
                <div className="space-y-0.5">
                  {categorySessions!.map((session) => (
                    <SessionItem
                      key={session.id}
                      session={session}
                      isActive={session.id === activeSessionId}
                      onSelect={() => setActiveSession(session.id)}
                      onDelete={() => deleteSession(session.id)}
                    />
                  ))}
                </div>
              </div>
            );
          })}

          {sessions.length === 0 && (
            <div className="text-center py-8">
              <MessageSquare className="w-8 h-8 text-slate-300 dark:text-slate-700 mx-auto mb-2" />
              <p className="text-xs text-slate-500 dark:text-slate-500">Henüz danışmanlık yok</p>
              <p className="text-[11px] text-slate-400 dark:text-slate-600 mt-0.5">
                Başlamak için &laquo;Yeni Danışmanlık&raquo; butonuna tıklayın
              </p>
            </div>
          )}
        </ScrollArea>
      </aside>
    </>
  );
}
