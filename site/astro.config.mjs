import { defineConfig } from "astro/config";
import tailwind from "tailwindcss";
import autoprefixer from "autoprefixer";
import sitemap from "@astrojs/sitemap";

export default defineConfig({
  site: "https://floodwatch.ph",
  integrations: [sitemap()],
  output: "static",
  vite: {
    css: { postcss: { plugins: [tailwind(), autoprefixer()] } },
    ssr: {
      noExternal: ["maplibre-gl"],
    },
  },
});
