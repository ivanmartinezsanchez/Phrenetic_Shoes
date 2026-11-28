// La API devuelve importes decimales como texto. No convertirlos a Number.
const integerFormat = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 });

export function formatEuro(value) {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(String(value));
  if (!match) return "No disponible";
  const euros = integerFormat.format(BigInt(match[1]));
  const cents = (match[2] || "").padEnd(2, "0");
  return `${euros},${cents}\u00a0€`;
}
