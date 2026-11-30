// Render one lift and landing from a baked sprite, with an anchored pickup effect.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { bakedFrames, spriteAt } from "../../pixelact/src/core/sprite.js";
import { composite, createFrame, createFx } from "../../pixelfx/src/core/index.js";
import * as burst from "../../pixelfx/src/fx/pickups/collect-burst.js";
import { encodePNG } from "../../pixelfx/tools/lib/png.mjs";

const [input, output] = process.argv.slice(2);
if (!input || !output) {
  console.error("usage: node bench/handoff.mjs FRAMES.json OUTPUT_DIR");
  process.exit(1);
}
const { palette, foot, effect, frames } = JSON.parse(readFileSync(input, "utf8"));
const drawing = bakedFrames(palette, foot, frames);
const mid = Math.min(1, drawing.length - 1);
const track = { frames: drawing, keys: [[0, 0], [0.12, mid, 0, -3], [0.24, 0]] };
const times = [0, 0.12, 0.24];
const size = Math.max(128, ...drawing.map((frame) => 2 * Math.max(-frame.x0, frame.x1, -frame.y0, frame.y1) + 12));
const floor = [Math.round(size / 2), Math.round(size / 2)];
mkdirSync(output, { recursive: true });
const anchorList = times.map((time, index) => {
  const { r, dx, dy } = spriteAt(track, time);
  const frame = createFrame(size, size);
  for (let i = 0; i < r.n; i++) {
    const x = floor[0] + dx + r.xs[i];
    const y = floor[1] + dy + r.ys[i];
    frame.color[y * frame.w + x] = r.color[i];
  }
  const anchor = effect.map((coordinate, axis) => floor[axis] + coordinate - foot[axis] + [dx, dy][axis]);
  // Collect burst draws its flash 30 pixels above its own floor origin.
  const fx = createFx(burst, { x: anchor[0], y: anchor[1] + 30, seed: 3 });
  fx.update(0.08);
  fx.draw(frame);
  assert(frame.light.some(Boolean) || frame.color.some((color) => color && !r.color.includes(color)));
  const rgba = composite(frame, new Uint8ClampedArray(size * size * 4));
  writeFileSync(resolve(output, `frame-${index}.png`), encodePNG(size, size, rgba));
  return { time, offset: [dx, dy], effect: anchor };
});
assert.deepEqual(anchorList[0].effect, anchorList[2].effect);
assert.equal(anchorList[1].effect[1], anchorList[0].effect[1] - 3);
writeFileSync(resolve(output, "anchors.json"), JSON.stringify({ floor, frames: anchorList }, null, 2) + "\n");
