import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev and preview proxy the API to the local backend; production serves both from one origin (Caddy).
const api = { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } };

export default defineConfig({ plugins: [react()], server: { proxy: api }, preview: { proxy: api } });
