/** Static export: every page is plain HTML/JS, so the site can be served from any static host (Vercel, Netlify, GitHub Pages). */
const nextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
};
export default nextConfig;
