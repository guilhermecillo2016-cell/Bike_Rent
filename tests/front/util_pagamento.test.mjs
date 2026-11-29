import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const Util = require("../../apresentacao/frontend/js/util.js");

test("todos os estados de pagamento têm rótulo", () => {
  assert.equal(Util.rotuloStatus("PENDENTE"), "Pendente");
  assert.equal(Util.rotuloStatus("APROVADO"), "Aprovado");
  assert.equal(Util.rotuloStatus("RECUSADO"), "Recusado");
  assert.equal(Util.rotuloStatus("CANCELADO"), "Cancelado");
});

test("pagamento cancelado usa o tom de estado final", () => {
  assert.equal(Util.tomDoStatus("CANCELADO"), "off");
});

test("contagem regressiva calcula segundos e formata MM:SS", () => {
  const agora = new Date("2026-11-29T12:00:00");
  const fim = new Date("2026-11-29T12:00:15");
  assert.equal(Util.segundosRestantes(fim.toISOString(), agora), 15);
  assert.equal(Util.contagemRegressiva(fim.toISOString(), agora), "00:15");
});

test("contagem regressiva nunca fica negativa e trata data inválida", () => {
  const agora = new Date("2026-11-29T12:00:00");
  assert.equal(Util.segundosRestantes("2026-11-29T11:59:59", agora), 0);
  assert.equal(Util.contagemRegressiva("não-é-data", agora), "00:00");
});
