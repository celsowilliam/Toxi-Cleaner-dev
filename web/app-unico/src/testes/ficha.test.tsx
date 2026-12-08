import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it } from "vitest";
import { Ficha } from "../Ficha";

afterEach(cleanup);

function Duas({ so = false }) {
  const [aberta, setAberta] = useState(0);
  const [v, setV] = useState(["", ""]);
  return <>{(so ? [0] : [0, 1]).map((i) => (
    <Ficha key={i} so={so} aberta={aberta === i} nome={`Nick ${i}`} id={`10${i}`} completa={!!v[i]} aoAbrir={() => setAberta(i)}>
      <input aria-label={`campo ${i}`} value={v[i]} onChange={(e) => setV((x) => x.map((t, k) => (k === i ? e.target.value : t)))} />
    </Ficha>
  ))}</>;
}
const topo = (i: number) => screen.getByRole("button", { name: new RegExp(`Nick ${i}`) });
const corpo = (i: number) => screen.getByLabelText(`campo ${i}`).closest(".ficha-corpo")!;

it("só a clicada fica aberta, com nick, ID e situação; nada digitado se perde", () => {
  render(<Duas />);
  expect(corpo(0).classList.contains("aberta")).toBe(true);
  expect(corpo(1).classList.contains("aberta")).toBe(false);
  fireEvent.change(screen.getByLabelText("campo 0"), { target: { value: "x" } });
  fireEvent.click(topo(1));
  expect(corpo(0).classList.contains("aberta")).toBe(false);
  expect(corpo(1).classList.contains("aberta")).toBe(true);
  expect(topo(0).textContent).toContain("100");
  expect(topo(0).textContent).toContain("Completa");
  expect(topo(1).textContent).toContain("Falta preencher");
  expect((screen.getByLabelText("campo 0") as HTMLInputElement).value).toBe("x");
});

it("com um jogador só não há cabeçalho e a ficha fica aberta", () => {
  render(<Duas so />);
  expect(screen.queryByRole("button")).toBeNull();
  expect(corpo(0).classList.contains("aberta")).toBe(true);
});
