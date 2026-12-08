import { expect, it } from "vitest";
import { alturaNova, MINIMO } from "../TextoLongo";

it("cresce com o espaço que sobra, encolhe quando falta e nunca passa do mínimo", () => {
  expect(alturaNova(120, 800, 600)).toBe(320);
  expect(alturaNova(320, 800, 800)).toBe(320);
  expect(alturaNova(320, 700, 800)).toBe(220);
  expect(alturaNova(200, 400, 900)).toBe(MINIMO);
});
