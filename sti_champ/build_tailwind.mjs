import fs from 'node:fs';
import path from 'node:path';
import tailwind from 'tailwindcss';
const root = path.dirname(new URL(import.meta.url).pathname);
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const js = fs.readFileSync(path.join(root, 'static/js/app.js'), 'utf8');
const source = fs.readFileSync(path.join(root, 'src/tailwind.css'), 'utf8');
const candidates = new Set();
for (const text of [html, js]) {
  for (const match of text.matchAll(/class\s*=\s*"([^"]+)"/g)) {
    for (const item of match[1].split(/\s+/)) if (item) candidates.add(item);
  }
  for (const match of text.matchAll(/classList\.(?:add|remove|toggle)\(['"]([^'"]+)/g)) {
    for (const item of match[1].split(/\s+/)) if (item) candidates.add(item);
  }
}
const compiler = await tailwind.compile(source);
const css = compiler.build([...candidates]);
fs.writeFileSync(path.join(root, 'static/css/tailwind.css'), css);
console.log(`Built Tailwind CSS with ${candidates.size} candidates (${css.length} bytes).`);
