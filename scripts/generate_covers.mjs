#!/usr/bin/env node
/**
 * Generate platform-exact studio covers for:
 * Part 1: SpatialView PBR Materials Vol 1 (Gumroad 1280x720 + 600x600, itch.io 630x500, Whop 1280x720)
 * Part 2: Whop 16:9 dark-studio cover upgrades for SpatialView Bundle & QuoteBlock for WooCommerce.
 */

import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const ROOT = '/Volumes/Data/projects/personal/spatialview-pbr-pack-vol1';
const CHROME_BIN =
  '/Volumes/Bulk/data/m6-dev-cache/puppeteer/chrome/mac_arm-156.0.8078.47/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';

const GUMROAD_DIR = '/Volumes/Data/projects/personal/khang-earning-income/marketplace-kits/gumroad';
const ITCH_DIR = '/Volumes/Data/projects/personal/khang-earning-income/marketplace-kits/itchio';
const KIT_WHOP_DIR = '/Volumes/Data/projects/personal/khang-earning-income/marketplace-kits/whop';
const HQ_WHOP_DIR = '/Volumes/Data/projects/personal/goal-100-hq/whop-covers';

function toDataUri(filePath, mime = 'image/png') {
  const buf = fs.readFileSync(filePath);
  return `data:${mime};base64,${buf.toString('base64')}`;
}

const SLUGS = [
  '01-boucle-cream',
  '02-warm-walnut',
  '03-natural-oak',
  '04-honed-travertine',
  '05-slate-charcoal-linen',
  '06-brushed-champagne-brass',
  '07-matte-ceramic-sand',
  '08-forest-velvet',
];

const BASE_CSS = `
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%;
    height: 100%;
    overflow: hidden;
    background-color: #0B0D12;
    background-image:
      linear-gradient(to right, rgba(244, 246, 250, 0.038) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(244, 246, 250, 0.038) 1px, transparent 1px);
    background-size: 40px 40px;
    color: #F4F6FA;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .badge-amber {
    display: inline-flex;
    align-items: center;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-weight: 500;
    color: #FCD34D;
    background: rgba(245, 158, 11, 0.12);
    border: 1.5px solid rgba(245, 158, 11, 0.55);
    border-radius: 10px;
    white-space: nowrap;
  }
  .badge-cobalt {
    display: inline-flex;
    align-items: center;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-weight: 500;
    color: #93C5FD;
    background: rgba(59, 130, 246, 0.14);
    border: 1.5px solid rgba(59, 130, 246, 0.55);
    border-radius: 10px;
    white-space: nowrap;
  }
  .whop-scrim {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 230px;
    background: linear-gradient(
      to top,
      #0B0D12 0%,
      rgba(11, 13, 18, 0.94) 48%,
      rgba(11, 13, 18, 0.52) 78%,
      rgba(11, 13, 18, 0) 100%
    );
    pointer-events: none;
    z-index: 10;
  }
`;

async function renderHtmlToPng(browser, html, width, height, outPath) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.setContent(html, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(150);
  await page.screenshot({ path: outPath, type: 'png' });
  await ctx.close();
  const sz = fs.statSync(outPath).size;
  console.log(`Saved ${outPath} (${width}x${height}, ${(sz / 1024).toFixed(1)} KB)`);
}

function buildPbrGridHtml(orbUris, gap = 14, radius = 14) {
  return orbUris
    .map(
      (uri) =>
        `<div style="background:#10141D;border:1.5px solid rgba(244,246,250,0.14);border-radius:${radius}px;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,0.45);aspect-ratio:1/1;">
           <img src="${uri}" style="width:100%;height:100%;object-fit:cover;display:block;" />
         </div>`
    )
    .join('');
}

async function main() {
  fs.mkdirSync(GUMROAD_DIR, { recursive: true });
  fs.mkdirSync(ITCH_DIR, { recursive: true });
  fs.mkdirSync(KIT_WHOP_DIR, { recursive: true });
  fs.mkdirSync(HQ_WHOP_DIR, { recursive: true });

  const orbUris = SLUGS.map((s) => toDataUri(path.join(ROOT, 'proof', `render-${s}.png`), 'image/png'));

  // Prepare clean cropped product UI shots for Part 2 via Python Pillow (read-only on source repos!)
  const { execFileSync } = await import('node:child_process');
  const cropDir = path.join(ROOT, 'proof', 'whop-crops');
  execFileSync(
    'uv',
    [
      'run',
      '--with',
      'pillow',
      'python3',
      '-c',
      `
from pathlib import Path
from PIL import Image

out = Path("${cropDir}")
out.mkdir(parents=True, exist_ok=True)

# SpatialView 3D viewer card from screenshot-1.png (full rounded 3D viewer panel with clean margin)
sv3d = Image.open("/Volumes/Data/projects/personal/spatialview-3d-ar/marketplace-kits/wp-org/screenshot-1.png").convert("RGB")
w, h = sv3d.size
sv3d_card = sv3d.crop((int(w*0.022), int(h*0.278), int(w*0.425), int(h*0.878)))
sv3d_card.save(out / "sv3d-card.png")

# SpatialView Wall Art frame viewer card from screenshot-1.png
svwa = Image.open("/Volumes/Data/projects/personal/spatialview-wall-art-ar/marketplace-kits/wp-org/screenshot-1.png").convert("RGB")
w2, h2 = svwa.size
svwa_card = svwa.crop((int(w2*0.022), int(h2*0.278), int(w2*0.425), int(h2*0.878)))
svwa_card.save(out / "svwa-card.png")

# QuoteBlock Checkout Block quote payment + fields from screenshot-2.png (clean full width)
qb = Image.open("/Volumes/Data/projects/personal/quoteblock-woocommerce/marketplace-kits/wp-org/screenshot-2.png").convert("RGB")
wq, hq = qb.size
qb_left = qb.crop((int(wq*0.020), int(hq*0.528), int(wq*0.678), int(hq*0.976)))
qb_left.save(out / "qb-quote-panel.png")
qb_right = qb.crop((int(wq*0.698), int(hq*0.086), int(wq*0.976), int(hq*0.432)))
qb_right.save(out / "qb-summary-panel.png")
print("Cropped UI panels:", sv3d_card.size, svwa_card.size, qb_left.size, qb_right.size)
`,
    ],
    { stdio: 'inherit' }
  );

  const sv3dUri = toDataUri(path.join(cropDir, 'sv3d-card.png'));
  const svwaUri = toDataUri(path.join(cropDir, 'svwa-card.png'));
  const qbLeftUri = toDataUri(path.join(cropDir, 'qb-quote-panel.png'));
  const qbRightUri = toDataUri(path.join(cropDir, 'qb-summary-panel.png'));

  const browser = await chromium.launch({
    executablePath: CHROME_BIN,
    headless: true,
  });

  try {
    // 1. Gumroad 1280x720 for SpatialView PBR Materials Vol 1
    await renderHtmlToPng(
      browser,
      `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
        <div style="width:1280px;height:720px;display:flex;align-items:center;justify-content:space-between;padding:56px 64px;gap:48px;position:relative;">
          <div style="position:absolute;right:120px;top:90px;width:620px;height:540px;background:radial-gradient(circle, rgba(245,158,11,0.12), transparent 68%);pointer-events:none;"></div>
          <div style="width:390px;display:flex;flex-direction:column;gap:24px;z-index:2;">
            <div style="width:52px;height:52px;border-radius:14px;background:#141821;border:1.5px solid rgba(245,158,11,0.45);display:flex;align-items:center;justify-content:center;">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L3 7v10l9 5 9-5V7l-9-5z"/><path d="M3 7l9 5 9-5"/><path d="M12 12v10"/></svg>
            </div>
            <h1 style="font-size:52px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;">SpatialView<br/>PBR Vol 1</h1>
            <div>
              <span class="badge-amber" style="font-size:19px;padding:10px 18px;">8x 2K PBR | 2 HDRI | GLB</span>
            </div>
          </div>
          <div style="width:720px;display:grid;grid-template-columns:repeat(4,1fr);gap:16px;z-index:2;">
            ${buildPbrGridHtml(orbUris, 16, 16)}
          </div>
        </div>
      </body></html>`,
      1280,
      720,
      path.join(GUMROAD_DIR, 'spatialview-pbr-pack-vol1-cover-1280x720.png')
    );

    // 2. Gumroad 600x600 thumbnail for SpatialView PBR Materials Vol 1
    await renderHtmlToPng(
      browser,
      `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
        <div style="width:600px;height:600px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:34px 36px;gap:24px;position:relative;">
          <div style="position:absolute;top:40px;width:460px;height:300px;background:radial-gradient(circle, rgba(245,158,11,0.12), transparent 68%);pointer-events:none;"></div>
          <div style="width:528px;display:grid;grid-template-columns:repeat(4,1fr);gap:12px;z-index:2;">
            ${buildPbrGridHtml(orbUris, 12, 12)}
          </div>
          <div style="display:flex;flex-direction:column;align-items:center;gap:14px;z-index:2;">
            <h1 style="font-size:44px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;text-align:center;">SpatialView PBR</h1>
            <span class="badge-amber" style="font-size:18px;padding:8px 18px;">8x 2K PBR | 2 HDRI | GLB</span>
          </div>
        </div>
      </body></html>`,
      600,
      600,
      path.join(GUMROAD_DIR, 'spatialview-pbr-pack-vol1-thumb-600x600.png')
    );

    // 3. itch.io 630x500 cover for SpatialView PBR Materials Vol 1
    await renderHtmlToPng(
      browser,
      `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
        <div style="width:630px;height:500px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px 30px;gap:18px;position:relative;">
          <div style="position:absolute;top:24px;width:520px;height:280px;background:radial-gradient(circle, rgba(245,158,11,0.11), transparent 70%);pointer-events:none;"></div>
          <div style="width:568px;display:grid;grid-template-columns:repeat(4,1fr);gap:11px;z-index:2;">
            ${buildPbrGridHtml(orbUris, 11, 11)}
          </div>
          <div style="display:flex;flex-direction:column;align-items:center;gap:11px;z-index:2;">
            <h1 style="font-size:38px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;text-align:center;">SpatialView PBR Vol 1</h1>
            <span class="badge-amber" style="font-size:16px;padding:7px 16px;">8x 2K PBR | 2 HDRI | Free MIT Sample</span>
          </div>
        </div>
      </body></html>`,
      630,
      500,
      path.join(ITCH_DIR, 'spatialview-pbr-pack-vol1-cover-630x500.png')
    );

    // 4. Whop 1280x720 cover for SpatialView PBR Materials Vol 1 (dark bottom headroom for Whop title overlay)
    const pbrWhopHtml = `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
      <div style="width:1280px;height:720px;position:relative;padding:48px 64px 200px;display:flex;align-items:center;justify-content:space-between;gap:42px;">
        <div style="position:absolute;right:120px;top:40px;width:620px;height:440px;background:radial-gradient(circle, rgba(245,158,11,0.13), transparent 68%);pointer-events:none;"></div>
        <div style="width:410px;display:flex;flex-direction:column;gap:20px;z-index:2;">
          <div style="width:50px;height:50px;border-radius:13px;background:#141821;border:1.5px solid rgba(245,158,11,0.45);display:flex;align-items:center;justify-content:center;">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L3 7v10l9 5 9-5V7l-9-5z"/><path d="M3 7l9 5 9-5"/><path d="M12 12v10"/></svg>
          </div>
          <h1 style="font-size:50px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;">SpatialView<br/>PBR Vol 1</h1>
          <div>
            <span class="badge-amber" style="font-size:18px;padding:9px 16px;">8x 2K PBR | 2 HDRI | GLB</span>
          </div>
        </div>
        <div style="width:684px;display:grid;grid-template-columns:repeat(4,1fr);gap:14px;z-index:2;">
          ${buildPbrGridHtml(orbUris, 14, 14)}
        </div>
        <div class="whop-scrim"></div>
      </div>
    </body></html>`;
    const pbrWhopHq = path.join(HQ_WHOP_DIR, 'spatialview-pbr-pack-vol1-whop-16x9.png');
    await renderHtmlToPng(browser, pbrWhopHtml, 1280, 720, pbrWhopHq);
    fs.copyFileSync(pbrWhopHq, path.join(KIT_WHOP_DIR, 'spatialview-pbr-pack-vol1-whop-1280x720.png'));

    // 5. Part 2A: SpatialView 3D & Wall-Art AR Studio Bundle Whop 16:9 dark-studio cover
    await renderHtmlToPng(
      browser,
      `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
        <div style="width:1280px;height:720px;position:relative;padding:42px 58px 188px;display:flex;align-items:center;justify-content:space-between;gap:38px;">
          <div style="position:absolute;right:110px;top:30px;width:680px;height:470px;background:radial-gradient(circle, rgba(59,130,246,0.16), transparent 68%);pointer-events:none;"></div>
          <div style="width:415px;display:flex;flex-direction:column;gap:20px;z-index:2;">
            <div style="width:52px;height:52px;border-radius:14px;background:#141821;border:1.5px solid rgba(59,130,246,0.5);display:flex;align-items:center;justify-content:center;">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#60A5FA" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/>
                <path d="M12 12l8-4.5"/>
                <path d="M12 12v9"/>
                <path d="M12 12L4 7.5"/>
              </svg>
            </div>
            <h1 style="font-size:48px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;">SpatialView 3D<br/>&amp; Wall-Art AR</h1>
            <div>
              <span class="badge-cobalt" style="font-size:17px;padding:9px 16px;">2 Woo Plugins | GLB + AR</span>
            </div>
          </div>
          <div style="width:724px;display:grid;grid-template-columns:1fr 1fr;gap:18px;z-index:2;align-items:center;">
            <div style="background:#141821;border:1.5px solid rgba(244,246,250,0.16);border-radius:18px;padding:7px;box-shadow:0 22px 44px rgba(0,0,0,0.58);">
              <div style="background:#F3F2EE;border-radius:12px;overflow:hidden;aspect-ratio:1/1.01;">
                <img src="${sv3dUri}" style="width:100%;height:100%;object-fit:contain;display:block;" />
              </div>
            </div>
            <div style="background:#141821;border:1.5px solid rgba(244,246,250,0.16);border-radius:18px;padding:7px;box-shadow:0 22px 44px rgba(0,0,0,0.58);">
              <div style="background:#F3F2EE;border-radius:12px;overflow:hidden;aspect-ratio:1/1.01;">
                <img src="${svwaUri}" style="width:100%;height:100%;object-fit:contain;display:block;" />
              </div>
            </div>
          </div>
          <div class="whop-scrim"></div>
        </div>
      </body></html>`,
      1280,
      720,
      path.join(HQ_WHOP_DIR, 'spatialview-bundle-whop-16x9.png')
    );

    // 6. Part 2B: QuoteBlock for WooCommerce Whop 16:9 dark-studio cover
    await renderHtmlToPng(
      browser,
      `<!doctype html><html><head><style>${BASE_CSS}</style></head><body>
        <div style="width:1280px;height:720px;position:relative;padding:42px 58px 188px;display:flex;align-items:center;justify-content:space-between;gap:36px;">
          <div style="position:absolute;right:100px;top:30px;width:690px;height:470px;background:radial-gradient(circle, rgba(59,130,246,0.16), transparent 68%);pointer-events:none;"></div>
          <div style="width:390px;display:flex;flex-direction:column;gap:20px;z-index:2;">
            <div style="width:52px;height:52px;border-radius:14px;background:#141821;border:1.5px solid rgba(59,130,246,0.5);display:flex;align-items:center;justify-content:center;">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#60A5FA" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="4" width="18" height="16" rx="2"/>
                <path d="M7 9h6"/>
                <path d="M7 13h10"/>
                <path d="M7 17h4"/>
              </svg>
            </div>
            <h1 style="font-size:48px;line-height:1.08;letter-spacing:-0.03em;font-weight:700;">QuoteBlock for<br/>WooCommerce</h1>
            <div>
              <span class="badge-cobalt" style="font-size:17px;padding:9px 16px;">HPOS + Checkout Block B2B</span>
            </div>
          </div>
          <div style="width:748px;display:grid;grid-template-columns:1.68fr 1fr;gap:16px;z-index:2;align-items:stretch;">
            <div style="background:#141821;border:1.5px solid rgba(244,246,250,0.16);border-radius:18px;padding:7px;box-shadow:0 22px 44px rgba(0,0,0,0.58);display:flex;">
              <div style="background:#FFFFFF;border-radius:12px;padding:10px;width:100%;display:flex;align-items:center;justify-content:center;">
                <img src="${qbLeftUri}" style="width:100%;height:auto;max-height:352px;object-fit:contain;display:block;" />
              </div>
            </div>
            <div style="background:#141821;border:1.5px solid rgba(244,246,250,0.16);border-radius:18px;padding:7px;box-shadow:0 22px 44px rgba(0,0,0,0.58);display:flex;">
              <div style="background:#FFFFFF;border-radius:12px;padding:8px;width:100%;display:flex;align-items:center;justify-content:center;">
                <img src="${qbRightUri}" style="width:100%;height:auto;max-height:352px;object-fit:contain;display:block;" />
              </div>
            </div>
          </div>
          <div class="whop-scrim"></div>
        </div>
      </body></html>`,
      1280,
      720,
      path.join(HQ_WHOP_DIR, 'quoteblock-whop-16x9.png')
    );
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
