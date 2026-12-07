import { fireEvent } from "@testing-library/react";

/** `fireEvent.change` que também escolhe na lista de motivos em etiquetas. */
export function trocar(el: Element, value: string) {
  if (!(el instanceof HTMLButtonElement && el.getAttribute("role") === "combobox")) { fireEvent.change(el, { target: { value } }); return; }
  fireEvent.click(el);
  const chips = Array.from(el.parentElement!.querySelectorAll<HTMLElement>("[data-valor]"));
  const chip = chips.find((c) => c.dataset.valor === value) ?? (value === "" ? chips.find((c) => c.getAttribute("aria-pressed") === "true") : undefined);
  if (chip) fireEvent.click(chip); else fireEvent.click(el);
}
