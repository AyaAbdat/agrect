import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { fileURLToPath, URL } from "node:url"
import { VitePWA } from "vite-plugin-pwa"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      // Registered in main.tsx so the app checks for a new version on open and every 30 min.
      injectRegister: false,
      manifest: {
        name: "AGRECT",
        short_name: "AGRECT",
        description: "Farm management — open field & orchards",
        lang: "fr",
        // Manifest spec allows "auto"; the plugin's type only lists ltr | rtl.
        dir: "auto" as "ltr",
        display: "standalone",
        start_url: "/today",
        scope: "/",
        theme_color: "#1B4332",
        background_color: "#F4F6F3",
        icons: [
          {
            src: "icons/pwa-192x192.png",
            sizes: "192x192",
            type: "image/png",
          },
          {
            src: "icons/pwa-512x512.png",
            sizes: "512x512",
            type: "image/png",
          },
          {
            src: "icons/maskable-icon-512x512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,ico,woff2}"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/v1\//],
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        skipWaiting: true,
        runtimeCaching: [
          {
            // Last data seen stays readable without a connection (D-122). Files, exports
            // and auth stay network-only; the cache is cleared on logout.
            urlPattern: ({ url, request }) =>
              request.method === "GET" &&
              url.pathname.startsWith("/v1/") &&
              !/\/(file|auth|login)(\/|$)|\.zip$|\/export/.test(url.pathname),
            handler: "NetworkFirst",
            options: {
              cacheName: "agrect-api",
              networkTimeoutSeconds: 5,
              expiration: { maxEntries: 400, maxAgeSeconds: 7 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            urlPattern: /\/v1\//,
            handler: "NetworkOnly",
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/v1": "http://127.0.0.1:8000",
    },
  },
})
