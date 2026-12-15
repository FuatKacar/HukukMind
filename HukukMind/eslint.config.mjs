// ─── ESLint Flat Config ──────────────────────────────────────────────────────
// Next.js 16'da `next lint` kaldırıldı; `eslint .` doğrudan çalıştırılır.
// eslint-config-next v16 hazır flat config dizileri export ettiği için
// @eslint/eslintrc / FlatCompat köprüsüne gerek yok.
import nextCoreWebVitals from 'eslint-config-next/core-web-vitals';
import nextTypeScript from 'eslint-config-next/typescript';

const eslintConfig = [
  {
    ignores: ['.next/**', 'node_modules/**', 'next-env.d.ts', 'tsconfig.tsbuildinfo'],
  },
  ...nextCoreWebVitals,
  ...nextTypeScript,
];

export default eslintConfig;
