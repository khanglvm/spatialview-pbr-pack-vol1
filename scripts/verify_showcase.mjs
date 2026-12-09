#!/usr/bin/env node
/**
 * Playwright verification for SpatialView PBR Materials Vol 1 showcase.
 * Checks 390x844 mobile iPhone + 1440x900 desktop, CLS = 0.0000,
 * 0 console/page errors, live WebGL material + HDRI switching, and saves screenshots.
 */

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const ROOT = '/Volumes/Data/projects/personal/spatialview-pbr-pack-vol1';
const DOCS_DIR = path.join(ROOT, 'docs');
const PROOF_DIR = path.join(ROOT, 'proof');
const CHROME_BIN =
  '/Volumes/Bulk/data/m6-dev-cache/puppeteer/chrome/mac_arm-156.0.8078.47/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.webp': 'image/webp',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
  '.hdr': 'application/octet-stream',
  '.glb': 'model/gltf-binary',
  '.zip': 'application/zip',
};

function startStaticServer(dir) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || '/').split('?')[0];
      let rel = decodeURIComponent(urlPath === '/' ? '/index.html' : urlPath);
      const filePath = path.join(dir, rel);
      if (!filePath.startsWith(dir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, url: `http://127.0.0.1:${addr.port}/` });
    });
  });
}

async function inspectViewport(browser, url, name, viewport, interact = false) {
  const context = await browser.newContext({
    viewport,
    deviceScaleFactor: 2,
  });
  const page = await context.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  const failedRequests = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(String(err)));
  page.on('requestfailed', (req) => {
    // Ignore external font blocking if offline, track local requests strictly
    if (req.url().startsWith('http://127.0.0.1')) {
      failedRequests.push(`${req.url()} (${req.failure()?.errorText || 'failed'})`);
    }
  });

  await page.addInitScript(() => {
    window.__clsValue = 0;
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) {
            window.__clsValue += entry.value;
          }
        }
      }).observe({ type: 'layout-shift', buffered: true });
    } catch {}
  });

  await page.goto(url, { waitUntil: 'networkidle' });
  // Wait for WebGL live stage to finish loading initial material + HDRI
  await page.waitForFunction(() => document.getElementById('orb-stage')?.classList.contains('is-live'), {
    timeout: 15000,
  });
  await page.waitForTimeout(700);

  const metrics = await page.evaluate(() => {
    const hScroll = document.documentElement.scrollWidth > window.innerWidth;
    const canvas = document.getElementById('orb-canvas');
    const title = document.querySelector('h1')?.textContent?.trim() || '';
    return {
      cls: Number((window.__clsValue || 0).toFixed(4)),
      horizontalOverflow: hScroll,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      canvasWidth: canvas?.width || 0,
      canvasHeight: canvas?.height || 0,
      title,
    };
  });

  const shotPath = path.join(PROOF_DIR, `showcase-${name}-${viewport.width}x${viewport.height}.png`);
  await page.screenshot({ path: shotPath, fullPage: false });

  let interactionResult = null;
  if (interact) {
    // Click Brushed Champagne Brass + switch to Warm Gallery HDRI
    await page.click('.swatch-btn[data-mat-id="06-brushed-champagne-brass"]');
    await page.click('.hdri-btn[data-hdri="studio-warm-gallery"]');
    await page.waitForTimeout(900);
    const activeName = await page.textContent('#active-material-name');
    const warmActive = await page.getAttribute('.hdri-btn[data-hdri="studio-warm-gallery"]', 'aria-pressed');
    const brassShot = path.join(PROOF_DIR, `showcase-desktop-brass-warm-${viewport.width}x${viewport.height}.png`);
    await page.screenshot({ path: brassShot, fullPage: false });
    interactionResult = { activeName, warmActive, brassShot };
  }

  await context.close();
  return {
    name,
    viewport,
    shotPath,
    metrics,
    consoleErrors,
    pageErrors,
    failedRequests,
    interactionResult,
  };
}

async function main() {
  const { server, url } = await startStaticServer(DOCS_DIR);
  const browser = await chromium.launch({
    executablePath: CHROME_BIN,
    headless: true,
    args: ['--enable-webgl', '--ignore-gpu-blocklist'],
  });

  try {
    const mobile = await inspectViewport(browser, url, 'mobile', { width: 390, height: 844 }, false);
    const desktop = await inspectViewport(browser, url, 'desktop', { width: 1440, height: 900 }, true);

    const summary = { mobile, desktop };
    fs.writeFileSync(path.join(PROOF_DIR, 'playwright-qa.json'), JSON.stringify(summary, null, 2));
    console.log(JSON.stringify(summary, null, 2));

    for (const r of [mobile, desktop]) {
      if (r.consoleErrors.length || r.pageErrors.length || r.failedRequests.length) {
        console.error(`Errors in ${r.name}:`, r.consoleErrors, r.pageErrors, r.failedRequests);
        process.exit(1);
      }
      if (r.metrics.cls > 0) {
        console.error(`Non-zero CLS in ${r.name}: ${r.metrics.cls}`);
        process.exit(1);
      }
      if (r.metrics.horizontalOverflow) {
        console.error(`Horizontal overflow in ${r.name}`);
        process.exit(1);
      }
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
