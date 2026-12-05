import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API = "http://127.0.0.1:37800";

// The build goes into the Python package, so `pipx install harness-audit` ships the web app without Node.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "../src/harness_audit/ui/static", emptyOutDir: true, sourcemap: false },
  server: {
    host: "127.0.0.1",
    proxy: {
      // The app's server accepts only its own host and origin; in development the Vite server stands in
      // for it. The session cookie is shared because cookies do not depend on the port.
      "/api": {
        target: API,
        changeOrigin: true,
        configure: (proxy) =>
          proxy.on("proxyReq", (req) => {
            const origin = req.getHeader("origin");
            if (typeof origin === "string" && /^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) req.setHeader("origin", API);
          }),
      },
    },
  },
});
