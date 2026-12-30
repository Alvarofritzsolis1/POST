import assert from "node:assert/strict";
import {test} from "node:test";
import {todayChile, rutValid, filterContractors, inductionFieldProblem, inductionFields,
  compatiblePrincipal, parseChileDate, formatChileDate, parseInductionPaste} from "../apps/frontend/src/javiera-induction-state.ts";

test("fecha de Chile: verano, invierno y rollover UTC", () => {
  assert.equal(todayChile(new Date("2026-12-29T02:59:59Z")), "2026-12-28");
  assert.equal(todayChile(new Date("2026-12-29T03:00:00Z")), "2026-12-29");
  assert.equal(todayChile(new Date("2026-07-01T03:59:59Z")), "2026-06-30");
  assert.equal(todayChile(new Date("2026-07-01T04:00:00Z")), "2026-07-01");
});
test("los ocho campos vacíos son pendientes, no errores", () => {
  for (const [field] of inductionFields) assert.equal(inductionFieldProblem(field, " ")?.kind, "pending");
});
test("los RUT, teléfonos, correos y longitudes inválidos sí son errores", () => {
  assert.equal(rutValid("12.345.678-5"), true);
  assert.equal(rutValid("12.345.678-0"), false);
  assert.equal(inductionFieldProblem("rut","12.345.678-0")?.kind,"error");
  assert.equal(inductionFieldProblem("email","error@")?.kind,"error");
  assert.equal(inductionFieldProblem("phone","no es teléfono")?.kind,"error");
  assert.equal(inductionFieldProblem("name","a")?.kind,"error");
  assert.equal(inductionFieldProblem("phone","+56 9 1234 5678"),null);
  assert.equal(inductionFieldProblem("email","qa@example.cl"),null);
});
test("búsqueda flexible por nombre, acentos y RUT", () => {
  const firms=[{id:"a",name:"Construcción QA",rut:"12.345.678-5"},{id:"b",name:"Otra empresa",rut:"11.111.111-1"}];
  assert.deepEqual(filterContractors(firms,"CONSTRUCCION").map(c=>c.id),["a"]);
  assert.deepEqual(filterContractors(firms,"12345678-5").map(c=>c.id),["a"]);
  assert.deepEqual(filterContractors(firms,"no coincide","b").map(c=>c.id),["b"]);
  assert.deepEqual(filterContractors(firms,"no coincide"),[]);
});
test("mandante compatible sin inventar identidad", () => {
  assert.equal(compatiblePrincipal("Constructora Pehuenche Ltda."),true);
  assert.equal(compatiblePrincipal("Pehuenche"),true);
  assert.equal(compatiblePrincipal(""),false);
  assert.equal(compatiblePrincipal("Otro mandante"),false);
});
test("pegado masivo reconoce etiquetas, rechaza duplicados e identidad protegida", () => {
  const ok=parseInductionPaste("Correo electrónico\tqa@example.cl\nphone\t+56 9 1234 5678");
  assert.deepEqual(ok,{updates:{email:"qa@example.cl",phone:"+56 9 1234 5678"},invalid:[]});
  const rejected=parseInductionPaste("RUT empresa\t12345678-5\nemail\tx@y.cl\nemail\ta@b.cl\nAutor\tQA",["rut"]);
  assert.deepEqual(rejected.invalid,["RUT empresa","email","Autor"]);
  assert.equal(rejected.updates.rut,undefined);
});

test("fecha chilena inequívoca y validación del calendario", () => {
  assert.equal(formatChileDate("2026-10-01"),"01/10/2026");
  assert.equal(parseChileDate("01/10/2026"),"2026-10-01");
  assert.equal(parseChileDate("2026-10-01"),"2026-10-01");
  assert.equal(parseChileDate("28122026"),"2026-12-28");
  assert.equal(parseChileDate(""),"");
  assert.equal(parseChileDate("31/02/2026"),null);
  assert.equal(parseChileDate("29/02/2026"),null);
  assert.equal(parseChileDate("29/02/2028"),"2028-02-29");
  assert.equal(parseChileDate("2026-13-01"),null);
});


// Same CI job covers the default batch workflow
import "./qa_javiera_batch.mjs";
