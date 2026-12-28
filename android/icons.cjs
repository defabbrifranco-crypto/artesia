// Ricava le icone Android da frontend/public/icon.svg. Serve Playwright; i PNG sono già nel repository.
const { chromium } = require(process.env.PLAYWRIGHT ?? "playwright");
const fs = require("node:fs");
const path = require("node:path");

const svg = fs.readFileSync(path.join(__dirname, "../frontend/public/icon.svg"), "utf8");
// nell'icona adattiva il disegno sta al centro, senza fondo: il fondo lo mette Android
const art = svg
  .replace(/<rect width="512" height="512"[^>]*\/>/, "")
  .replace(/(<svg[^>]*>)/, '$1<g transform="translate(256 256) scale(0.72) translate(-256 -258)">')
  .replace("</svg>", "</g></svg>");

(async () => {
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const page = await browser.newPage();
  async function render(source, size, file) {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(`<style>body{margin:0}svg{display:block;width:${size}px;height:${size}px}</style>${source}`);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    await page.screenshot({ path: file, omitBackground: true });
  }
  const densities = { mdpi: 48, hdpi: 72, xhdpi: 96, xxhdpi: 144, xxxhdpi: 192 };
  for (const [name, size] of Object.entries(densities)) {
    await render(svg, size, path.join(__dirname, `res/mipmap-${name}/ic_launcher.png`));
  }
  await render(art, 432, path.join(__dirname, "res/drawable-xxxhdpi/ic_foreground.png"));
  await browser.close();
})();
