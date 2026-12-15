/** @type {import('next').NextConfig} */
const nextConfig = {
  // ─── Backend API Proxy ─────────────────────────────────────────────────────
  // Tüm /api/* isteklerini backend'e (localhost:8000) yönlendirir.
  // Bu sayede frontend ve backend aynı origin'den çalışır,
  // CORS sorunları ortadan kalkar ve tek port yeterli olur.
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: 'http://localhost:8000/:path*',
      },
    ];
  },
};

export default nextConfig;
