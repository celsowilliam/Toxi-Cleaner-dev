import { useLayoutEffect, useRef, type TextareaHTMLAttributes } from "react";

export const MINIMO = 120;

/** A altura que faz a tela ocupar a janela: o campo cresce com o que sobra e encolhe até o mínimo (aí a tela rola). */
export const alturaNova = (atual: number, janela: number, conteudo: number) => Math.max(MINIMO, Math.floor(atual + janela - conteudo));

export function TextoLongo(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const campo = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const t = campo.current;
    // tela cheia (análise): ela é fixa e não entra na conta da janela, o campo crescia sem parar. Ali segue só o texto.
    if (t?.closest(".cheia")) {
      const caber = () => {
        t.style.height = "auto";
        t.style.height = `${Math.max(MINIMO, t.scrollHeight + 2)}px`;
      };
      let largura = -1;
      const olhoL = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => {
        if (t.clientWidth !== largura) { largura = t.clientWidth; requestAnimationFrame(caber); }   // só a largura: a altura é nossa
      });
      olhoL?.observe(t);
      t.addEventListener("input", caber);
      caber();
      return () => { olhoL?.disconnect(); t.removeEventListener("input", caber); };
    }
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
  useLayoutEffect(() => {
    const t = campo.current;
    if (t?.closest(".cheia")) { t.style.height = "auto"; t.style.height = `${Math.max(MINIMO, t.scrollHeight + 2)}px`; }
  }, [props.value]);
  return <textarea ref={campo} {...props} />;
}
