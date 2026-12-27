import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    host: "127.0.0.1",
    port: 5174,
    strictPort: true,
    proxy: {
      "/healthz": "http://127.0.0.1:8000",
      "/meta": "http://127.0.0.1:8000",
      "/research": "http://127.0.0.1:8000",
    },
  },
});

