'use client';
// ─── Mobile Navigation Component ─────────────────────────────────────────────
import React from 'react';
import { Menu, Scale } from 'lucide-react';
import { useChatStore } from '@/store/chatStore';
import { ThemeToggle } from '@/components/ui/ThemeToggle';

export default function MobileNav() {
  const toggleSidebar = useChatStore((s) => s.toggleSidebar);

  return (
    <div className="lg:hidden flex-shrink-0 h-14 flex items-center justify-between px-4 bg-white/80 dark:bg-slate-900/80 border-b border-slate-200 dark:border-slate-800 backdrop-blur-sm z-30">
      <button
        onClick={toggleSidebar}
        className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 transition-colors cursor-pointer"
        aria-label="Menüyü aç"
        id="mobile-menu-btn"
      >
        <Menu className="w-5 h-5" />
      </button>

      <div className="flex items-center gap-2">
        <div className="w-7 h-7 rounded-md bg-gradient-to-br from-amber-500/20 to-amber-600/10 border border-amber-500/30 flex items-center justify-center shadow-sm">
          <Scale className="w-4 h-4 text-amber-600 dark:text-amber-500" />
        </div>
        <span className="text-base font-bold text-slate-900 dark:text-slate-100 tracking-tight">
          Hukuk<span className="text-amber-600 dark:text-amber-500">Mind</span>
        </span>
      </div>

      <ThemeToggle />
    </div>
  );
}
