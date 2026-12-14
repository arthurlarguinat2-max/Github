#!/usr/bin/env node
// Exécute un programme Plume avec l'interprète JavaScript.
//   node cli.js programme.plm            (les lignes de l'entrée standard répondent à saisis)
//   node cli.js -e 'affiche(1 + 1)'
"use strict";
const fs = require("fs");
const Plume = require("./plume.js");

const args = process.argv.slice(2);
const source = args[0] === "-e" ? args[1] : fs.readFileSync(args[0], "utf8");
let entrees = null; // lues seulement si saisis() est appelé
const lireEntrees = () => {
  try { return fs.readFileSync(0, "utf8").split("\n"); } catch (_) { return []; }
};

try {
  const exec = Plume.lancer(source, { sortie: (t) => process.stdout.write(t + "\n") });
  let r = exec.suivant();
  while (r.etat !== "fini") {
    let reponse;
    if (r.etat === "saisie") {
      process.stdout.write(r.question); // comme input() en Python
      entrees ??= lireEntrees();
      reponse = entrees.shift() ?? "";
    }
    r = exec.suivant(reponse);
  }
} catch (e) {
  if (!(e instanceof Plume.Erreur)) throw e;
  const prefixe = e.genre === "syntaxe" ? "Erreur de syntaxe — " : "Erreur — ";
  process.stderr.write(prefixe + e.toString() + "\n");
  process.exit(1);
}
