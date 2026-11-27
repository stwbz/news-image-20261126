// main.ts — entrypoint for the news-image-20261126 bounty.
//
// The newspaper image is rendered ahead of time by build_image.py (pure
// Pillow, deterministic, no network). This program is only the copier the
// harness runs: it validates the pre-rendered entry.png and copies it to
// the harness output directory. Two runs on the same input produce
// byte-identical output.
import { copyFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SOURCE = join(HERE, "entry.png");
const OUT_DIR = process.env.MAKEFUN_OUTPUT_DIR ?? "out";
const DEST = join(OUT_DIR, "entry.png");

if (!existsSync(SOURCE)) {
  console.error(`entry.png not found next to main.ts: ${SOURCE}`);
  process.exit(1);
}
const bytes = readFileSync(SOURCE);
if (bytes.length > 1024 * 1024) {
  console.error(`entry.png is ${bytes.length} bytes, over the 1 MiB cap`);
  process.exit(1);
}
// PNG signature: 89 50 4E 47 0D 0A 1A 0A
const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
for (let i = 0; i < PNG_MAGIC.length; i++) {
  if (bytes[i] !== PNG_MAGIC[i]) {
    console.error("entry.png is not a PNG file");
    process.exit(1);
  }
}
mkdirSync(OUT_DIR, { recursive: true });
copyFileSync(SOURCE, DEST);
// Post-copy integrity check: the file the harness will grade must be
// byte-identical to the validated source, not just "copied without error".
const copied = readFileSync(DEST);
const copiedDigest = createHash("sha256").update(copied).digest("hex");
const sourceDigest = createHash("sha256").update(bytes).digest("hex");
if (copiedDigest !== sourceDigest) {
  console.error(`copy mismatch: source ${sourceDigest}, dest ${copiedDigest}`);
  process.exit(1);
}
console.log(`Wrote ${DEST} (${bytes.length} bytes, sha256 ${sourceDigest})`);
