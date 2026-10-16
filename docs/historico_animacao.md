# Histórico GC: estudo da animação de gamersclub.com.br/bans (somente leitura)

Medido num navegador descartável (só GET e cliques nos filtros públicos), sem copiar código ou assets.
- Barras empilhadas (`BarStack`): `transition: height 0.42s cubic-bezier(0.22, 0.61, 0.36, 1)` (ease-out, equivale a
  `easeOutCubic`); as ~30 barras mudam juntas, sem escalonar; hover usa `transform/filter 0.15s ease`.
- Medição por quadro ao trocar de aba: ~389 ms de duração, progresso 0,24 em ~55 ms e 0,86 em ~200 ms (ease-out).
- Abas/chips: `all 0.16s ease`. Números dos cartões: sem contagem (aparecem direto). Keyframes: shimmer, fade/scale 0.95→1.
- Plano para o app (pendente): mesma curva (`EASE_OUT_CUBIC`) porém LENTA (~900 ms); pool fixo de barras com `animate`
  em altura/largura (barras que somem encolhem a 0, novas crescem de 0); segmentos por categoria com altura animada e
  eixo/máximo reajustando; count-up/down nos 4 cartões por tween em thread (~30 fps, `page.update(*controles)`);
  entrada com `animate_opacity`/`animate_offset`; rótulos do eixo com `AnimatedSwitcher`.
