import {defineConfig} from 'vite';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';

// Change the network-only worker whenever the compiled UI/manifest changes.
export default defineConfig({
 base:'/saturday_ops/static/app/',
 server:{proxy:{'/sat':{target:'http://127.0.0.1:8069',changeOrigin:false}}},
 build:{sourcemap:false},
 plugins:[{
  name:'saturday-worker-build-identity',
  apply:'build',
  configResolved(config){output=resolve(config.root,config.build.outDir);},
  closeBundle(){
   const worker=resolve(output,'sw.js');
   const hash=createHash('sha256');
   for(const file of ['index.html','manifest.webmanifest','icon-192.png','icon-512.png','sw.js'])hash.update(readFileSync(resolve(output,file)));
   writeFileSync(worker,readFileSync(worker,'utf8')+'\n// build: '+hash.digest('hex')+'\n');
  }
 }]
});
let output='';
