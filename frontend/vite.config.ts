import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: Object.fromEntries(
      ["/browse", "/vend", "/dialogue", "/recommendation-feedback", "/source", "/demo", "/import", "/stored", "/check"].map(
        route => [route, "http://127.0.0.1:8001"],
      ),
    ),
  },
});
