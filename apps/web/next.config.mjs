const api = process.env.API_URL || "http://localhost:8000";

export default {
  // Same-origin proxy so the session cookie never crosses sites. API_URL is read at build time.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};
