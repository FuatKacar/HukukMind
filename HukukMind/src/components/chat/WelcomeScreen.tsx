'use client';
// ─── Hoş Geldiniz Ekranı ────────────────────────────────────────────────────
import React from 'react';
import { Scale, BookOpen, Gavel, Shield, FileText } from 'lucide-react';
import { useChatStore } from '@/store/chatStore';

const suggestions = [
  {
    icon: Gavel,
    title: 'İş Hukuku',
    description: 'İhbar süreleri ve fesih hakları',
    query: 'Türkiye\'de iş sözleşmesinin feshinde ihbar süreleri nelerdir?',
  },
  {
    icon: Shield,
    title: 'Anayasa Hukuku',
    description: 'Temel hak ve özgürlükler',
    query: 'T.C. Anayasası\'nda temel hak ve özgürlükler nelerdir?',
  },
  {
    icon: BookOpen,
    title: 'Ceza Hukuku',
    description: 'Suç ve cezalar hakkında bilgi',
    query: 'Türk Ceza Kanunu\'nda hayata karşı suçlar nelerdir?',
  },
  {
    icon: FileText,
    title: 'Medeni Hukuk',
    description: 'Hukukun kaynakları ve uygulanması',
    query: 'Türk hukuk sisteminde hukukun kaynakları nelerdir?',
  },
];

export default function WelcomeScreen() {
  const sendMessage = useChatStore((s) => s.sendMessage);
  const isLoading = useChatStore((s) => s.isLoading);

  // sendMessage aktif oturum yoksa zaten oluşturuyor; ayrıca createSession
  // çağırmak gereksiz bir oturum yaratma riski taşıyordu.
  const handleSuggestionClick = async (query: string) => {
    if (isLoading) return;
    await sendMessage(query);
  };

  return (
    <div className="flex-1 flex items-center justify-center p-6">
      <div className="max-w-2xl w-full text-center">
        {/* Logo & Başlık */}
        <div className="mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-amber-500/10 to-amber-600/5 dark:from-amber-500/20 dark:to-amber-600/10 border border-amber-500/30 dark:border-amber-500/20 mb-4 shadow-sm">
            <Scale className="w-8 h-8 text-amber-600 dark:text-amber-500" />
          </div>
          <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100 tracking-tight">
            Hukuk<span className="text-amber-600 dark:text-amber-500">Mind</span>
          </h1>
          <p className="mt-2 text-slate-600 dark:text-slate-400 text-sm max-w-md mx-auto">
            Yapay zeka destekli hukuk araştırma asistanınız. Kanunlar, maddeler
            ve mevzuat hakkında sorularınızı sorun.
          </p>
        </div>

        {/* Öneri Kartları */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {suggestions.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.title}
                onClick={() => handleSuggestionClick(item.query)}
                className="group text-left p-4 rounded-xl bg-white dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700/40 hover:bg-slate-50 dark:hover:bg-slate-800/70 hover:border-slate-300 dark:hover:border-slate-600/60 shadow-sm transition-all duration-200 cursor-pointer"
                id={`suggestion-${item.title.toLowerCase().replace(/\s+/g, '-')}`}
              >
                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0 w-9 h-9 rounded-lg bg-slate-100 dark:bg-slate-700/60 group-hover:bg-amber-100 dark:group-hover:bg-amber-500/10 flex items-center justify-center transition-colors duration-200">
                    <Icon className="w-4 h-4 text-slate-500 dark:text-slate-400 group-hover:text-amber-600 dark:group-hover:text-amber-500 transition-colors duration-200" />
                  </div>
                  <div>
                    <h3 className="text-sm font-medium text-slate-900 dark:text-slate-200 group-hover:text-amber-700 dark:group-hover:text-slate-100 transition-colors">
                      {item.title}
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-500 mt-0.5 group-hover:text-slate-600 dark:group-hover:text-slate-400 transition-colors">
                      {item.description}
                    </p>
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Alt ipucu */}
        <p className="mt-6 text-xs text-slate-500 dark:text-slate-600">
          Göndermek için <kbd className="px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-400 text-[10px] font-mono shadow-sm">Enter</kbd> · Yeni satır için <kbd className="px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-400 text-[10px] font-mono shadow-sm">Shift + Enter</kbd>
        </p>
      </div>
    </div>
  );
}
