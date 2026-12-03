// Write assets/breadboard.svg from the drawing code in docs/breadboard.html.
// usage: node tools/make_breadboard.mjs   (no browser and no packages needed)
import fs from 'node:fs';

const root = new URL('../', import.meta.url);
const html = fs.readFileSync(new URL('docs/breadboard.html', root), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const [, viewBox, label] = html.match(/<svg id="map" viewBox="([^"]+)"[^>]*aria-label="([^"]+)"/);
const vars = Object.fromEntries([...html.matchAll(/(--[\w-]+):\s*(#[0-9a-f]+)/gi)].map((m) => [m[1], m[2]]));

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const color = (s) => String(s).replace(/var\((--[\w-]+)\)/g, (_, name) => {
  if (!vars[name]) throw new Error(`unknown colour ${name}`);
  return vars[name];
});
class Node {
  constructor(name) { this.name = name; this.attrs = []; this.children = []; this.textContent = ''; }
  setAttribute(k, v) { this.attrs.push(` ${k}="${esc(color(v))}"`); }
  appendChild(c) { this.children.push(c); }
  toString() {
    return `<${this.name}${this.attrs.join('')}>${esc(this.textContent)}${this.children.join('')}</${this.name}>\n`;
  }
}
const map = new Node('g');
new Function('document', script)({ getElementById: () => map, createElementNS: (_, n) => new Node(n) });

fs.writeFileSync(new URL('assets/breadboard.svg', root),
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}" font-family="system-ui, sans-serif" role="img" aria-label="${label}">\n`
  + `<rect width="100%" height="100%" rx="14" fill="${vars['--card-bg']}"/>\n${map}</svg>\n`);
console.log('Wrote assets/breadboard.svg');
