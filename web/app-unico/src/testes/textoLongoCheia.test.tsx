import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { MINIMO, TextoLongo } from "../TextoLongo";

afterEach(cleanup);
it("na tela cheia a altura segue o texto, não a janela", () => {
  const { container } = render(<main className="principal"><div className="cheia"><TextoLongo value="curto" onChange={() => {}} /></div></main>);
  expect(container.querySelector("textarea")!.style.height).toBe(`${MINIMO}px`);
});
