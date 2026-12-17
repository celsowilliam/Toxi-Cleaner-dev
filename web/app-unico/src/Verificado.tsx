import { BadgeCheck } from "lucide-react";

/** O verificado verde ao lado de uma conta que o app confirmou. */
export default function Verificado() {
  return <BadgeCheck size={16} aria-label="Verificado" style={{ color: "var(--ok)", verticalAlign: "-3px", marginRight: 6 }} />;
}
