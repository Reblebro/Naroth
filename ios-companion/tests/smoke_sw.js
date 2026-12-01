/* Check atomic cache install and refusal of a mismatched app.js asset. */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const {webcrypto} = require('crypto');
const base = path.resolve(__dirname,'..');
const source = fs.readFileSync(path.join(base,'sw.js'),'utf8');

async function run(shouldTamper) {
  const listeners = {};
  const stored = new Map();
  let activated = false;
  const cache = {
    async put(k,v) {stored.set(k,Buffer.from(await v.arrayBuffer()));},
    async match(k) {return stored.get(k);}
  };
  const sandbox = {
    self: {location:{origin:'https://seth.example'},
      addEventListener(name,callback) {listeners[name] = callback;},
      skipWaiting() {activated = true;},clients:{claim:async()=>{}}},
    caches: {open:async()=>cache,keys:async()=>[]},
    crypto: webcrypto, fetch: async function(url) {
      const file = url === '/' ? 'index.html' : url.slice(1);
      let bytes=fs.readFileSync(path.join(base,file));
      if (shouldTamper && url === '/app.js') bytes=Buffer.from('unexpected content');
      return new Response(bytes,{status:200});
    },
    Promise, URL, Uint8Array, Array, Error
  };
  vm.runInNewContext(source,sandbox,{filename:'sw.js'});
  let installed;
  listeners.install({waitUntil(promise){installed=promise;}});
  if (shouldTamper) {
    let failed=false;
    try {await installed;} catch (error) {failed=String(error).includes('Inconsistent');}
    if (!failed || activated || stored.size) throw new Error('tampered shell was accepted');
  } else {
    await installed;
    if (!activated || stored.size!==8) throw new Error('verified app shell not activated');
  }
}
run(false).then(()=>run(true)).then(()=>console.log('Service worker integrity smoke: verified + tamper rejected')).catch(e=>{console.error(e);process.exitCode=1;});
