'use client';
// ─── Hata Sınırı (Error Boundary) ────────────────────────────────────────────
// Render sırasında oluşan bir hata, sınır olmadığında tüm React ağacını
// söküyor ve kullanıcı bomboş beyaz ekranla kalıyordu.
import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

interface Props {
  children: React.ReactNode;
}

interface State {
  error: Error | null;
}

export default class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    // Uzak hata izleme (Sentry vb.) eklendiğinde bağlanacak yer burası.
    console.error('Beklenmeyen arayüz hatası:', error, info.componentStack);
  }

  private handleReset = () => {
    this.setState({ error: null });
  };

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <div className="h-screen flex items-center justify-center p-6 bg-slate-50 dark:bg-slate-950">
        <div className="max-w-md w-full text-center">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-red-100 dark:bg-red-500/10 border border-red-200 dark:border-red-500/20 mb-4">
            <AlertTriangle className="w-6 h-6 text-red-600 dark:text-red-400" />
          </div>
          <h1 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Beklenmeyen bir hata oluştu
          </h1>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
            Arayüz bu bölümü görüntüleyemedi. Tekrar denemek sorunu çözebilir.
          </p>
          <button
            type="button"
            onClick={this.handleReset}
            className="inline-flex items-center gap-2 mt-5 px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-sm font-medium transition-colors cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" />
            Tekrar dene
          </button>
        </div>
      </div>
    );
  }
}
