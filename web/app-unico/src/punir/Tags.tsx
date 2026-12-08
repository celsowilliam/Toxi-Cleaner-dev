import { useState } from "react";

// Várias contas num campo só (desenho B): cada uma vira uma etiqueta. O valor mandado é "uma por linha", como antes,
// já contando o que ainda está sendo digitado.

const partes = (t: string) => t.split(/[\s,;]+/).filter(Boolean);

export default function Tags({ rotulo, dica, aoMudar, inicial }: { rotulo: string; dica: string; aoMudar: (v: string) => void; inicial?: string }) {
  const [e, setE] = useState<{ tags: string[]; resto: string }>({ tags: partes(inicial ?? ""), resto: "" });
  const gravar = (tags: string[], resto: string) => {
    setE({ tags: [...new Set(tags)], resto });
    aoMudar([...new Set([...tags, ...partes(resto)])].join("\n"));
  };
  const escrever = (texto: string) => {
    const p = texto.split(/[\s,;]+/);
    const resto = p.pop() ?? "";
    gravar([...e.tags, ...p.filter(Boolean)], resto);
  };
  const fechar = () => { if (e.resto) gravar([...e.tags, e.resto], ""); };
  return (
    <div className="rec-tags" onClick={(ev) => { if (ev.target === ev.currentTarget) ev.currentTarget.querySelector("textarea")?.focus(); }}>
      {e.tags.map((t) => (
        <span key={t} className="rec-tag">{t}
          <button type="button" aria-label={`Tirar ${t}`} onClick={() => gravar(e.tags.filter((x) => x !== t), e.resto)}>×</button>
        </span>
      ))}
      <textarea rows={1} aria-label={rotulo} placeholder={e.tags.length ? "" : dica} value={e.resto} maxLength={6000}
                onChange={(ev) => escrever(ev.target.value)} onBlur={() => fechar()}
                onKeyDown={(ev) => {
                  if (ev.key === "Enter") { ev.preventDefault(); fechar(); }
                  else if (ev.key === "Backspace" && !e.resto && e.tags.length) gravar(e.tags.slice(0, -1), "");
                }} />
    </div>
  );
}
