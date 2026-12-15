'use client';
// ─── Main Page ───────────────────────────────────────────────────────────────
import Sidebar from '@/components/layout/Sidebar';
import MobileNav from '@/components/layout/MobileNav';
import ChatWindow from '@/components/chat/ChatWindow';

export default function Home() {
  return (
    <div className="h-screen flex flex-col lg:flex-row overflow-hidden">
      {/* Mobile top navigation */}
      <MobileNav />

      {/* Sidebar — fixed on desktop, overlay on mobile */}
      <Sidebar />

      {/* Main chat area */}
      <ChatWindow />
    </div>
  );
}
