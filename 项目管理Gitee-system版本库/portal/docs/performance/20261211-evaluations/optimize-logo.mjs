import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const source = "E:\\2026ZZY\\应用门户系统\\saas_jx_system\\portal\\apps\\web\\public\\hzx-01.png";
const outputDir = path.dirname(source);
const toolDir = path.join(process.env.TEMP || "", "portal-perf-tools");
const playwrightPath = path.join(toolDir, "node_modules", "playwright", "index.mjs");
const { chromium } = await import(pathToFileURL(playwrightPath).href);

const browser = await chromium.launch({
  executablePath: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  headless: true,
});
const page = await browser.newPage();
const dataUrl = `data:image/png;base64,${fs.readFileSync(source).toString("base64")}`;

for (const width of [384, 256]) {
  const result = await page.evaluate(
    async ({ dataUrl, width }) => {
      const image = new Image();
      image.src = dataUrl;
      await image.decode();
      const height = Math.round((image.naturalHeight / image.naturalWidth) * width);
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext("2d");
      context.imageSmoothingEnabled = true;
      context.imageSmoothingQuality = "high";
      context.drawImage(image, 0, 0, width, height);
      return {
        height,
        base64: canvas.toDataURL("image/webp", 0.9).split(",")[1],
      };
    },
    { dataUrl, width }
  );
  const target = path.join(outputDir, `hzx-01-${width}.webp`);
  fs.writeFileSync(target, Buffer.from(result.base64, "base64"));
  console.log(`${target} ${result.height}px ${fs.statSync(target).size} bytes`);
}

await browser.close();
