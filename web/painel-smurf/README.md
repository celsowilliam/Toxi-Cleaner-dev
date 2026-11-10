# Painel de Smurf (fonte React)

Página do Painel de Smurf, servida pelo app só em `127.0.0.1` (`modulos/garga/painel_smurf/servidor.py`).

Compilar (a saída vai para `modulos/garga/painel_smurf/estatico`, que é o que entra no repositório e no exe):

```
npm ci --ignore-scripts
npm run build
```

Não use `vite dev`/`npm run dev`: o servidor de desenvolvimento do Vite 5 tem falha conhecida (esbuild) e o projeto não precisa dele.
