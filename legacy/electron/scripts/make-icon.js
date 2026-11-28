// Generates build/icon.png (512x512) and src/assets/tray.png (32x32) with no dependencies.
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

function crc32(buf) {
  let c, crc = 0xffffffff;
  for (let n = 0; n < buf.length; n++) {
    c = (crc ^ buf[n]) & 0xff;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    crc = (crc >>> 8) ^ c;
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type, data) {
  const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
  const td = Buffer.concat([Buffer.from(type), data]);
  const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(td));
  return Buffer.concat([len, td, crc]);
}

function png(size, pixel) {
  const raw = Buffer.alloc((size * 4 + 1) * size);
  for (let y = 0; y < size; y++) {
    raw[y * (size * 4 + 1)] = 0;
    for (let x = 0; x < size; x++) {
      const [r, g, b, a] = pixel(x, y, size);
      const i = y * (size * 4 + 1) + 1 + x * 4;
      raw[i] = r; raw[i + 1] = g; raw[i + 2] = b; raw[i + 3] = a;
    }
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0); ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; ihdr[9] = 6; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', zlib.deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

// Anti-aliased tomato: red body, green leaf, white clock hand.
function tomato(x, y, s) {
  const SS = 3; let acc = [0, 0, 0, 0];
  for (let sy = 0; sy < SS; sy++) for (let sx = 0; sx < SS; sx++) {
    const u = (x + (sx + 0.5) / SS) / s, v = (y + (sy + 0.5) / SS) / s;
    let c = [0, 0, 0, 0];
    const dx = u - 0.5, dy = v - 0.55;
    const body = (dx * dx) / (0.42 * 0.42) + (dy * dy) / (0.39 * 0.39) <= 1;
    if (body) {
      const shade = Math.max(0, Math.min(1, 1 - (dx + dy + 0.3) * 0.5));
      c = [Math.round(230 * shade + 25), Math.round(70 * shade + 10), Math.round(60 * shade + 10), 255];
      // clock hands
      const handV = Math.abs(dx) < 0.025 && dy < 0.02 && dy > -0.22;
      const handH = Math.abs(dy) < 0.025 && dx > -0.02 && dx < 0.16;
      if (handV || handH) c = [255, 255, 255, 255];
    }
    // leaf / star on top
    const lx = u - 0.5, ly = v - 0.17;
    const ang = Math.atan2(ly, lx), r = Math.hypot(lx, ly);
    const star = r < 0.08 + 0.07 * Math.max(0, Math.cos(ang * 5)) && v < 0.3;
    const stem = Math.abs(lx) < 0.025 && v > 0.04 && v < 0.18;
    if (star || stem) c = [70, 170, 80, 255];
    acc = acc.map((a, i) => a + c[i]);
  }
  return acc.map(a => Math.round(a / (SS * SS)));
}

fs.mkdirSync(path.join(__dirname, '..', 'build'), { recursive: true });
fs.mkdirSync(path.join(__dirname, '..', 'src', 'assets'), { recursive: true });
fs.writeFileSync(path.join(__dirname, '..', 'build', 'icon.png'), png(512, tomato));
fs.writeFileSync(path.join(__dirname, '..', 'src', 'assets', 'icon.png'), png(256, tomato));
fs.writeFileSync(path.join(__dirname, '..', 'src', 'assets', 'tray.png'), png(32, tomato));
console.log('Icons written.');
