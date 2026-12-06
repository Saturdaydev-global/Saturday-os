import {defineConfig} from 'vite';
export default defineConfig({base:'/saturday_ops/static/app/',server:{proxy:{'/sat':{target:'http://127.0.0.1:8069',changeOrigin:false}}},build:{sourcemap:false}});
