import { defineConfig } from "vitest/config";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  server: { port: 5173, fs: { allow: [".."] } }, // ../shared/receipt_templates.json is shared with the API
  build: { target: "es2022" },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
  plugins: [
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "DCS Milk Collection",
        short_name: "DCS Milk",
        description: "Offline-first milk collection and quality screening for dairy cooperative secretaries",
        theme_color: "#0b6b3a",
        background_color: "#ffffff",
        display: "standalone",
        start_url: ".",
        icons: [{ src: "icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any maskable" }],
      },
      workbox: {
        // Precache the whole app shell so every screen works with no network.
        globPatterns: ["**/*.{js,css,html,svg,json,woff2}"],
        navigateFallback: "index.html",
        cleanupOutdatedCaches: true,
      },
    }),
  ],
});
