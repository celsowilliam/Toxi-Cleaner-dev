import { useLayoutEffect, useRef, type TextareaHTMLAttributes } from "react";

export const MINIMO = 120;

/** A altura que faz a tela ocupar a janela: o campo cresce com o que sobra e encolhe até o mínimo (aí a tela rola). */
export const alturaNova = (atual: number, janela: number, conteudo: number) => Math.max(MINIMO, Math.floor(atual + janela - conteudo));

export function TextoLongo(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const campo = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const t = campo.current;
    const janela = t?.closest<HTMLElement>(".principal");
    if (!t || !janela || typeof ResizeObserver === "undefined") return;
    const medir = () => {
      if (getComputedStyle(t).visibility === "hidden") { t.style.height = `${MINIMO}px`; return; }     // ficha encolhida
      const conteudo = [...janela.children].reduce((s, x) => s + (x as HTMLElement).offsetHeight, 0);
      const h = alturaNova(t.offsetHeight, janela.clientHeight, conteudo);
      if (Math.abs(h - t.offsetHeight) > 1) t.style.height = `${h}px`;
    };
    const olho = new ResizeObserver(() => requestAnimationFrame(medir));
    [janela, ...janela.children].forEach((x) => olho.observe(x));
    t.addEventListener("transitionend", medir);
    document.addEventListener("transitionend", medir);
    medir();
    return () => { olho.disconnect(); t.removeEventListener("transitionend", medir); document.removeEventListener("transitionend", medir); };
  }, []);
  return <textarea ref={campo} {...props} />;
}
