three.js r187 (npm: three@0.187.0, MIT License — LICENSE файлын қараңыз)

three.min.js — толық кітапхана емес: entry.js-те аталған бөліктер ғана (3D модель үшін).
Қайта жинау:
  npm install three@0.187.0 esbuild
  npx esbuild entry.js --bundle --format=iife --global-name=THREE --minify --target=es2018 --outfile=three.min.js
