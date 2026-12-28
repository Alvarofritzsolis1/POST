// Date of the document in Chile, independent of the browser's timezone.
export function todayChile(now = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Santiago", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(now);
  const part = (name: string) => parts.find(p => p.type === name)?.value || "";
  return [part("year"), part("month"), part("day")].join("-");
}

export const inductionFields = [
  ["name", "Razón social", "text"], ["rut", "RUT empresa", "text"],
  ["representative_name", "Nombre del representante legal", "text"],
  ["representative_rut", "RUT del representante legal", "text"],
  ["address", "Dirección de la empresa", "text"], ["email", "Correo electrónico", "email"],
  ["phone", "Teléfono", "tel"], ["specialty", "Especialidad", "text"],
] as const;
export type InductionField = typeof inductionFields[number][0];
export type InductionValues = Record<InductionField, string>;
export type InductionContractor = {id: string; name: string; rut: string};

export function rutValid(value: string): boolean {
  const normalized = value.replace(/[.\-\s]/g, "").toUpperCase();
  if (!/^\d{7,8}[\dK]$/.test(normalized)) return false;
  const digits = normalized.slice(0, -1);
  const total = [...digits].reverse().reduce((sum, d, i) => sum + Number(d) * (2 + i % 6), 0);
  const check = 11 - total % 11;
  return normalized.at(-1) === (check === 11 ? "0" : check === 10 ? "K" : String(check));
}

export type FieldProblem = {kind: "pending" | "error"; message: string};
export function inductionFieldProblem(key: InductionField, raw: string): FieldProblem | null {
  const value = raw.trim();
  if (!value) return {kind: "pending", message: "Completa este dato."};
  if (key === "rut" || key === "representative_rut") {
    return rutValid(value) ? null : {kind: "error", message: "RUT inválido."};
  }
  if (key === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))
    return {kind: "error", message: "Correo inválido."};
  if (key === "phone" && (!/^[0-9+()\- ]+$/.test(value) || !/^\d{7,15}$/.test(value.replace(/\D/g, ""))))
    return {kind: "error", message: "Teléfono inválido."};
  if (value.length < 2) return {kind: "error", message: "Dato demasiado corto."};
  return null;
}

const searchKey = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  .toLocaleLowerCase("es").replace(/[.\-\s]/g, "");
export function filterContractors(contractors: InductionContractor[], query: string, selected = "") {
  const key = searchKey(query);
  return contractors.filter(c => c.id === selected || !key || searchKey(c.name + c.rut).includes(key));
}

export function compatiblePrincipal(principal: string): boolean {
  const key = principal.toLowerCase().replace(/[^a-z0-9]+/g, "");
  return ["constructorapehuenchelimitada", "constructorapehuencheltda", "pehuenchelimitada",
    "pehuencheltda", "constructorapehuenche", "pehuenche"].includes(key);
}

export function parseInductionPaste(text:string, locked:readonly InductionField[] = []) {
  const updates:Partial<InductionValues> = {};
  const invalid:string[] = [];
  for (const row of text.split(/\r?\n/).filter(line => line.trim())) {
    const [label,...rest] = row.split("\t");
    const field = inductionFields.find(([key,name]) => searchKey(key) === searchKey(label) || searchKey(name) === searchKey(label));
    if (!field || rest.length !== 1 || locked.includes(field[0]) || field[0] in updates) {
      invalid.push(label.trim() || "Fila sin campo"); continue;
    }
    updates[field[0]] = rest[0].trim();
  }
  return {updates,invalid};
}
