// robot.mjs + three.js -> robot/robot3d.js (window.ROBOT3D). Manba va robot.js Maktab ilovasi (maktab-vazifa-bot/robot_manba) bilan bir xil: o'zgarsa ikkalasiga ko'chir.
// three va esbuild D:/3d_vosita/sahna dan olinadi. robot3d.js xeshi robot.js dagi V3 ga, robot.js xeshi HTML dagi ?v= ga yoziladi.
import{createRequire}from'module';import{fileURLToPath}from'url';import{createHash}from'crypto';import path from'path';import fs from'fs';
const V=process.env.VOSITA||'D:/3d_vosita/sahna',J=path.dirname(fileURLToPath(import.meta.url)),I=path.join(J,'..'),{build}=createRequire(V+'/package.json')('esbuild'),chiq=path.join(I,'robot/robot3d.js'),rj=path.join(I,'robot/robot.js');
const xesh=f=>createHash('sha256').update(fs.readFileSync(f)).digest('hex').slice(0,10),yama=(f,a,b)=>{const t=fs.readFileSync(f,'utf8');fs.writeFileSync(f,t.replace(a,b))};
await build({entryPoints:[path.join(J,'robot.mjs')],outfile:chiq,bundle:true,minify:true,format:'iife',globalName:'ROBOT3D',target:'chrome90',nodePaths:[V+'/node_modules'],legalComments:'inline'});
yama(rj,/V3 = "[^"]*"/,`V3 = "${xesh(chiq)}"`);yama(path.join(I,'webapp/index.html'),/robot\/robot\.js\?v=\w*/,'robot/robot.js?v='+xesh(rj));console.log(Math.round(fs.statSync(chiq).size/1024)+' KB');
