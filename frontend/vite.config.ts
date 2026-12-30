import { defineConfig } from "vite";
// Keep whichever React plugin import your template created (plugin-react or plugin-react-swc)
import react from "@vitejs/plugin-react";
// Tailwind v4's Vite plugin: scans your files and generates only the classes you use
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
});