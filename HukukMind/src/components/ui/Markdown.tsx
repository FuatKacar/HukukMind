'use client';
// ─── Markdown Renderer Component ─────────────────────────────────────────────
import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';

interface MarkdownProps {
  content: string;
}

const components: Components = {
  h1: ({ children }) => (
    <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100 mt-4 mb-2 first:mt-0">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100 mt-3 mb-2 first:mt-0">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-base font-semibold text-slate-800 dark:text-slate-200 mt-2 mb-1 first:mt-0">
      {children}
    </h3>
  ),
  p: ({ children }) => (
    <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed mb-2 last:mb-0">{children}</p>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-slate-900 dark:text-slate-100">{children}</strong>
  ),
  em: ({ children }) => (
    <em className="italic text-slate-700 dark:text-slate-300">{children}</em>
  ),
  ul: ({ children }) => (
    <ul className="list-disc list-inside space-y-1 mb-2 text-sm text-slate-700 dark:text-slate-300 ml-2">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal list-inside space-y-1 mb-2 text-sm text-slate-700 dark:text-slate-300 ml-2">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{children}</li>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-amber-600/60 dark:border-amber-500/60 pl-4 py-1 my-2 bg-amber-50 dark:bg-amber-500/5 rounded-r-lg text-slate-700 dark:text-slate-300">
      {children}
    </blockquote>
  ),
  code: ({ children, className }) => {
    const isInline = !className;
    if (isInline) {
      return (
        <code className="bg-slate-100 dark:bg-slate-700/50 text-amber-700 dark:text-amber-300 px-1.5 py-0.5 rounded text-sm font-mono border border-slate-200 dark:border-transparent">
          {children}
        </code>
      );
    }
    return (
      <code className="block bg-slate-50 dark:bg-slate-800/80 text-slate-800 dark:text-slate-200 p-4 rounded-lg text-sm font-mono overflow-x-auto my-2 border border-slate-200 dark:border-slate-700/50">
        {children}
      </code>
    );
  },
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-amber-600 dark:text-amber-500 hover:text-amber-700 dark:hover:text-amber-400 underline underline-offset-2 transition-colors"
    >
      {children}
    </a>
  ),
  hr: () => <hr className="border-slate-200 dark:border-slate-700 my-3" />,
  table: ({ children }) => (
    <div className="overflow-x-auto my-2">
      <table className="w-full text-sm text-left text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded-lg">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-slate-50 dark:bg-slate-700/50 text-slate-900 dark:text-slate-200 border-b border-slate-200 dark:border-slate-700">{children}</thead>
  ),
  th: ({ children }) => (
    <th className="px-3 py-2 font-semibold border-b border-slate-200 dark:border-slate-600">{children}</th>
  ),
  td: ({ children }) => (
    <td className="px-3 py-2 border-b border-slate-100 dark:border-slate-700/50">{children}</td>
  ),
};

export default function Markdown({ content }: MarkdownProps) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {content}
    </ReactMarkdown>
  );
}
