/* Plume — interprète JavaScript (portage fidèle de plume.py).
 *
 * Différence avec la version Python : l'interprète est écrit avec des
 * générateurs (function*). Il peut ainsi se mettre en pause :
 *   - pour attendre une réponse de saisis(),
 *   - régulièrement, pour laisser respirer la page (boucles infinies, bouton Stop).
 *
 * Utilisation :
 *   const exec = Plume.lancer(source, { sortie: t => ... });
 *   exec.suivant(reponse?) -> { etat: "pause" | "saisie" | "fini", question? }
 *   (lève une Plume.Erreur en cas d'erreur)
 */
(function (racine) {
  "use strict";

  // ═════════════════════════════════════════════════════════════
  //  Erreurs
  // ═════════════════════════════════════════════════════════════
  class Erreur extends Error {
    constructor(message, ligne, genre) {
      super(message);
      this.message = message;
      this.ligne = ligne ?? null;
      this.genre = genre || "execution"; // "syntaxe" | "execution"
    }
    toString() {
      return this.ligne != null ? `Ligne ${this.ligne} : ${this.message}` : this.message;
    }
  }
  const syntaxe = (m, l) => new Erreur(m, l, "syntaxe");
  const execution = (m, l) => new Erreur(m, l, "execution");

  // ═════════════════════════════════════════════════════════════
  //  1. Lexeur
  // ═════════════════════════════════════════════════════════════
  const MOTS_CLES = new Set([
    "soit", "si", "alors", "sinon", "fin", "tant", "que", "faire",
    "pour", "dans", "fonction", "retourne", "arrête", "continue",
    "et", "ou", "non", "vrai", "faux", "rien",
  ]);
  const ALIAS = { arrete: "arrête" };
  const SYMBOLES = [
    "==", "!=", "<=", ">=", "+=", "-=",
    "+", "-", "*", "/", "%", "<", ">", "=",
    "(", ")", "[", "]", "{", "}", ",", ":", ".",
  ];
  const estChiffre = (c) => c >= "0" && c <= "9";
  const estLettre = (c) => /[\p{L}_]/u.test(c);
  const estAlnum = (c) => /[\p{L}\p{N}_]/u.test(c);

  function decouper(source) {
    const jetons = [];
    let i = 0, ligne = 1, saut = true;
    const ajouter = (type, valeur) => {
      jetons.push({ type, valeur, ligne, saut });
      saut = false;
    };
    while (i < source.length) {
      const c = source[i];
      if (c === "\n") { ligne++; saut = true; i++; }
      else if (c === " " || c === "\t" || c === "\r") i++;
      else if (c === "#") { while (i < source.length && source[i] !== "\n") i++; }
      else if (estChiffre(c)) {
        const debut = i;
        while (i < source.length && estChiffre(source[i])) i++;
        if (source[i] === "." && estChiffre(source[i + 1] || "")) {
          i++;
          while (i < source.length && estChiffre(source[i])) i++;
        }
        ajouter("NOMBRE", Number(source.slice(debut, i)));
      } else if (c === '"') {
        i++;
        let texte = "";
        const ligneDebut = ligne;
        while (i < source.length && source[i] !== '"') {
          if (source[i] === "\\" && i + 1 < source.length) {
            i++;
            const e = { n: "\n", t: "\t", '"': '"', "\\": "\\" }[source[i]];
            texte += e !== undefined ? e : "\\" + source[i];
          } else {
            if (source[i] === "\n") ligne++;
            texte += source[i];
          }
          i++;
        }
        if (i >= source.length) throw syntaxe('texte non terminé (il manque un ")', ligneDebut);
        i++;
        ajouter("TEXTE", texte);
      } else if (estLettre(c)) {
        const debut = i;
        while (i < source.length && estAlnum(source[i])) i++;
        let mot = source.slice(debut, i);
        mot = ALIAS[mot] || mot;
        ajouter(MOTS_CLES.has(mot) ? "MOT" : "NOM", mot);
      } else {
        const s = SYMBOLES.find((s) => source.startsWith(s, i));
        if (!s) throw syntaxe(`caractère inattendu « ${c} »`, ligne);
        ajouter("SYMBOLE", s);
        i += s.length;
      }
    }
    jetons.push({ type: "FIN_FICHIER", valeur: null, ligne, saut: true });
    return jetons;
  }

  // ═════════════════════════════════════════════════════════════
  //  2. Analyseur → arbre ({ t: "Genre", ..., ligne })
  // ═════════════════════════════════════════════════════════════
  class Analyseur {
    constructor(jetons) { this.j = jetons; this.pos = 0; }
    get courant() { return this.j[this.pos]; }
    avancer() {
      const j = this.j[this.pos];
      if (j.type !== "FIN_FICHIER") this.pos++;
      return j;
    }
    voit(type, valeur) {
      const j = this.courant;
      return j.type === type && (valeur === undefined || j.valeur === valeur);
    }
    accepte(type, valeur) {
      if (this.voit(type, valeur)) { this.avancer(); return true; }
      return false;
    }
    attend(type, valeur, contexte) {
      if (this.voit(type, valeur)) return this.avancer();
      const attendu = valeur !== undefined ? `« ${valeur} »` : type.toLowerCase();
      const suite = contexte ? " " + contexte : "";
      throw syntaxe(`j'attendais ${attendu}${suite}, mais j'ai trouvé ${this.decrire(this.courant)}`,
        this.courant.ligne);
    }
    decrire(j) {
      if (j.type === "FIN_FICHIER") return "la fin du fichier";
      if (j.type === "TEXTE") return `le texte "${j.valeur}"`;
      return `« ${j.valeur} »`;
    }

    programme() {
      const instrs = [];
      while (!this.voit("FIN_FICHIER")) instrs.push(this.instruction());
      return instrs;
    }
    bloc(...fins) {
      const instrs = [];
      while (!fins.some((f) => this.voit("MOT", f))) {
        if (this.voit("FIN_FICHIER")) {
          throw syntaxe(`bloc non fermé : il manque ${fins.map((f) => `« ${f} »`).join(" ou ")}`,
            this.courant.ligne);
        }
        instrs.push(this.instruction());
      }
      return instrs;
    }

    instruction() {
      const j = this.courant;
      if (j.type === "MOT") {
        switch (j.valeur) {
          case "soit": return this.declaration();
          case "si": this.avancer(); return this.suiteSi(j.ligne);
          case "tant": return this.tantQue();
          case "pour": return this.pour();
          case "fonction":
            if (this.j[this.pos + 1].type === "NOM") {
              this.avancer();
              const nom = this.avancer().valeur;
              return { t: "Declaration", nom, valeur: this.fonctionSuite(nom, j.ligne), ligne: j.ligne };
            }
            break;
          case "retourne": {
            this.avancer();
            let valeur = null;
            if (!this.courant.saut && !this.finDeBloc()) valeur = this.expression();
            return { t: "Retourne", valeur, ligne: j.ligne };
          }
          case "arrête": this.avancer(); return { t: "Arrete", ligne: j.ligne };
          case "continue": this.avancer(); return { t: "Continue", ligne: j.ligne };
        }
      }
      const expr = this.expression();
      for (const op of ["=", "+=", "-="]) {
        if (this.accepte("SYMBOLE", op)) {
          if (expr.t !== "Variable" && expr.t !== "Indice") {
            throw syntaxe("on ne peut affecter qu'à une variable ou un élément", j.ligne);
          }
          return { t: "Affectation", cible: expr, op, valeur: this.expression(), ligne: j.ligne };
        }
      }
      return { t: "ExprInstr", expression: expr, ligne: j.ligne };
    }
    finDeBloc() {
      return this.voit("FIN_FICHIER") || this.voit("MOT", "fin") || this.voit("MOT", "sinon");
    }
    declaration() {
      const ligne = this.avancer().ligne;
      const nom = this.attend("NOM", undefined, "après « soit »").valeur;
      this.attend("SYMBOLE", "=", `après « soit ${nom} »`);
      return { t: "Declaration", nom, valeur: this.expression(), ligne };
    }
    suiteSi(ligne) {
      const condition = this.expression();
      this.attend("MOT", "alors", "après la condition du « si »");
      const alors = this.bloc("sinon", "fin");
      let sinon = [];
      if (this.accepte("MOT", "sinon")) {
        if (this.voit("MOT", "si")) {
          const l = this.avancer().ligne;
          return { t: "Si", condition, alors, sinon: [this.suiteSi(l)], ligne };
        }
        sinon = this.bloc("fin");
      }
      this.attend("MOT", "fin", "pour fermer le « si »");
      return { t: "Si", condition, alors, sinon, ligne };
    }
    tantQue() {
      const ligne = this.avancer().ligne;
      this.attend("MOT", "que", "après « tant »");
      const condition = this.expression();
      this.attend("MOT", "faire", "après la condition du « tant que »");
      const corps = this.bloc("fin");
      this.avancer();
      return { t: "TantQue", condition, corps, ligne };
    }
    pour() {
      const ligne = this.avancer().ligne;
      const variable = this.attend("NOM", undefined, "après « pour »").valeur;
      this.attend("MOT", "dans", `après « pour ${variable} »`);
      const iterable = this.expression();
      this.attend("MOT", "faire", "dans la boucle « pour »");
      const corps = this.bloc("fin");
      this.avancer();
      return { t: "Pour", variable, iterable, corps, ligne };
    }
    fonctionSuite(nom, ligne) {
      this.attend("SYMBOLE", "(", "pour ouvrir les paramètres");
      const parametres = [];
      if (!this.voit("SYMBOLE", ")")) {
        do parametres.push(this.attend("NOM", undefined, "comme paramètre").valeur);
        while (this.accepte("SYMBOLE", ","));
      }
      this.attend("SYMBOLE", ")", "pour fermer les paramètres");
      const corps = this.bloc("fin");
      this.avancer();
      return { t: "FonctionLit", nom, parametres, corps, ligne };
    }

    expression() { return this.ou(); }
    ou() {
      let g = this.et();
      while (this.voit("MOT", "ou")) {
        const ligne = this.avancer().ligne;
        g = { t: "Logique", gauche: g, op: "ou", droite: this.et(), ligne };
      }
      return g;
    }
    et() {
      let g = this.non();
      while (this.voit("MOT", "et")) {
        const ligne = this.avancer().ligne;
        g = { t: "Logique", gauche: g, op: "et", droite: this.non(), ligne };
      }
      return g;
    }
    non() {
      if (this.voit("MOT", "non")) {
        const ligne = this.avancer().ligne;
        return { t: "Unaire", op: "non", operande: this.non(), ligne };
      }
      return this.comparaison();
    }
    binaires(suivant, ops) {
      let g = suivant();
      while (this.courant.type === "SYMBOLE" && ops.includes(this.courant.valeur)) {
        const op = this.avancer();
        g = { t: "Binaire", gauche: g, op: op.valeur, droite: suivant(), ligne: op.ligne };
      }
      return g;
    }
    comparaison() { return this.binaires(() => this.somme(), ["==", "!=", "<", ">", "<=", ">="]); }
    somme() { return this.binaires(() => this.produit(), ["+", "-"]); }
    produit() { return this.binaires(() => this.unaire(), ["*", "/", "%"]); }
    unaire() {
      if (this.voit("SYMBOLE", "-")) {
        const ligne = this.avancer().ligne;
        return { t: "Unaire", op: "-", operande: this.unaire(), ligne };
      }
      return this.suffixe();
    }
    suffixe() {
      let expr = this.primaire();
      for (;;) {
        if (this.courant.saut) break; // « ( » en début de ligne = nouvelle instruction
        if (this.voit("SYMBOLE", "(")) {
          const ligne = this.avancer().ligne;
          expr = { t: "Appel", fonction: expr, arguments: this.listeExpressions(")"), ligne };
        } else if (this.voit("SYMBOLE", "[")) {
          const ligne = this.avancer().ligne;
          const indice = this.expression();
          this.attend("SYMBOLE", "]", "pour fermer l'indice");
          expr = { t: "Indice", objet: expr, indice, ligne };
        } else if (this.voit("SYMBOLE", ".")) {
          const ligne = this.avancer().ligne;
          const cle = this.attend("NOM", undefined, "après « . »").valeur;
          expr = { t: "Indice", objet: expr, indice: { t: "Litteral", valeur: cle, ligne }, ligne };
        } else break;
      }
      return expr;
    }
    listeExpressions(fermeture) {
      const elements = [];
      while (!this.voit("SYMBOLE", fermeture)) {
        elements.push(this.expression());
        if (!this.accepte("SYMBOLE", ",")) break;
      }
      this.attend("SYMBOLE", fermeture);
      return elements;
    }
    primaire() {
      const j = this.courant;
      if (j.type === "NOMBRE" || j.type === "TEXTE") {
        this.avancer();
        return { t: "Litteral", valeur: j.valeur, ligne: j.ligne };
      }
      if (j.type === "NOM") {
        this.avancer();
        return { t: "Variable", nom: j.valeur, ligne: j.ligne };
      }
      if (j.type === "MOT") {
        if (j.valeur === "vrai" || j.valeur === "faux" || j.valeur === "rien") {
          this.avancer();
          return { t: "Litteral", valeur: { vrai: true, faux: false, rien: null }[j.valeur], ligne: j.ligne };
        }
        if (j.valeur === "fonction") {
          this.avancer();
          return this.fonctionSuite(null, j.ligne);
        }
      }
      if (j.type === "SYMBOLE" && j.valeur === "(") {
        this.avancer();
        const e = this.expression();
        this.attend("SYMBOLE", ")", "pour fermer la parenthèse");
        return e;
      }
      if (j.type === "SYMBOLE" && j.valeur === "[") {
        this.avancer();
        return { t: "ListeLit", elements: this.listeExpressions("]"), ligne: j.ligne };
      }
      if (j.type === "SYMBOLE" && j.valeur === "{") {
        this.avancer();
        const paires = [];
        while (!this.voit("SYMBOLE", "}")) {
          let cle;
          if (this.courant.type === "NOM") {
            const cj = this.avancer();
            cle = { t: "Litteral", valeur: cj.valeur, ligne: cj.ligne };
          } else cle = this.expression();
          this.attend("SYMBOLE", ":", "entre la clé et la valeur");
          paires.push([cle, this.expression()]);
          if (!this.accepte("SYMBOLE", ",")) break;
        }
        this.attend("SYMBOLE", "}", "pour fermer le dictionnaire");
        return { t: "DicoLit", paires, ligne: j.ligne };
      }
      throw syntaxe(`expression attendue, mais j'ai trouvé ${this.decrire(j)}`, j.ligne);
    }
  }

  const analyser = (source) => new Analyseur(decouper(source)).programme();

  // ═════════════════════════════════════════════════════════════
  //  3. Valeurs
  // ═════════════════════════════════════════════════════════════
  // nombre → number, texte → string, booléen → boolean, rien → null,
  // liste → Array, dictionnaire → Map, fonction → Fonction | Native
  class Fonction {
    constructor(nom, parametres, corps, fermeture) {
      Object.assign(this, { nom, parametres, corps, fermeture });
    }
  }
  class Native {
    constructor(nom, code, generateur) { Object.assign(this, { nom, code, generateur }); }
  }

  const estNombre = (v) => typeof v === "number";
  const estEntier = (v) => Number.isInteger(v);
  const caracteres = (s) => Array.from(s);

  function nomType(v) {
    if (v === null || v === undefined) return "rien";
    if (typeof v === "boolean") return "booléen";
    if (typeof v === "number") return "nombre";
    if (typeof v === "string") return "texte";
    if (Array.isArray(v)) return "liste";
    if (v instanceof Map) return "dictionnaire";
    if (v instanceof Fonction || v instanceof Native) return "fonction";
    return "inconnu";
  }

  function nombreEnTexte(n) {
    if (Number.isNaN(n)) return "nan";
    if (n === Infinity) return "inf";
    if (n === -Infinity) return "-inf";
    if (Number.isInteger(n) && Math.abs(n) < 1e16) return String(n === 0 ? 0 : n);
    // Même écriture que Python : notation scientifique hors de [1e-4, 1e16[.
    const [mantisse, e] = n.toExponential().split("e");
    const exp = Number(e);
    if (exp >= -4 && exp < 16) return String(n);
    return `${mantisse}e${exp < 0 ? "-" : "+"}${String(Math.abs(exp)).padStart(2, "0")}`;
  }

  function enTexte(v, imbrique) {
    if (v === null || v === undefined) return "rien";
    if (v === true) return "vrai";
    if (v === false) return "faux";
    if (typeof v === "number") return nombreEnTexte(v);
    if (typeof v === "string") return imbrique ? `"${v}"` : v;
    if (Array.isArray(v)) return "[" + v.map((e) => enTexte(e, true)).join(", ") + "]";
    if (v instanceof Map) {
      return "{" + [...v].map(([k, e]) => `${enTexte(k, true)}: ${enTexte(e, true)}`).join(", ") + "}";
    }
    if (v instanceof Fonction) return `<fonction ${v.nom || "anonyme"}>`;
    if (v instanceof Native) return `<fonction native ${v.nom}>`;
    return String(v);
  }

  const estVrai = (v) => v !== null && v !== undefined && v !== false;

  function egal(a, b) {
    if ((typeof a === "boolean") !== (typeof b === "boolean")) return false;
    if (Array.isArray(a) && Array.isArray(b)) {
      return a.length === b.length && a.every((e, i) => egal(e, b[i]));
    }
    if (a instanceof Map && b instanceof Map) {
      if (a.size !== b.size) return false;
      for (const [k, v] of a) if (!b.has(k) || !egal(v, b.get(k))) return false;
      return true;
    }
    return a === b;
  }

  // Arrondi « à la française » : 2.5 → 3, -2.5 → -3 (identique dans plume.py).
  function arrondir(x, chiffres) {
    const f = 10 ** chiffres;
    const r = (Math.sign(x) * Math.floor(Math.abs(x) * f + 0.5)) / f;
    return r === 0 ? 0 : r;
  }

  // ═════════════════════════════════════════════════════════════
  //  4. Interprète
  // ═════════════════════════════════════════════════════════════
  class Environnement {
    constructor(parent) { this.vars = new Map(); this.parent = parent || null; }
    declarer(nom, valeur) { this.vars.set(nom, valeur); }
    trouver(nom) {
      for (let e = this; e; e = e.parent) if (e.vars.has(nom)) return e;
      return null;
    }
    lire(nom, ligne) {
      const e = this.trouver(nom);
      if (!e) throw execution(`la variable « ${nom} » n'existe pas (déclare-la avec « soit ${nom} = … »)`, ligne);
      return e.vars.get(nom);
    }
    modifier(nom, valeur, ligne) {
      const e = this.trouver(nom);
      if (!e) throw execution(`la variable « ${nom} » n'existe pas (déclare-la avec « soit ${nom} = … »)`, ligne);
      e.vars.set(nom, valeur);
    }
  }

  // Signaux internes
  class Retour { constructor(v) { this.valeur = v; } }
  const ARRET = { signal: "arrête" };
  const SUITE = { signal: "continue" };

  const LIMITE_PROFONDEUR = 400;
  const TRANCHE_MS = 12; // temps de calcul avant de rendre la main à la page

  class Interprete {
    constructor(options = {}) {
      this.sortie = options.sortie || ((t) => console.log(t));
      this.globales = new Environnement();
      this.profondeur = 0;
      this.compteur = 0;
      this.debutTranche = Date.now();
      this.installerNatives();
    }

    installerNatives() {
      const self = this;
      const verifie = (cond, msg) => { if (!cond) throw execution(msg); };
      const liste = (nom, l) => verifie(Array.isArray(l), `${nom}() attend une liste, pas un ${nomType(l)}`);
      const texte = (nom, t) => verifie(typeof t === "string", `${nom}() attend un texte, pas un ${nomType(t)}`);
      const nombre = (nom, n) => verifie(estNombre(n), `${nom}() attend un nombre, pas un ${nomType(n)}`);
      const comparables = (nom, l) => {
        verifie(l.every(estNombre) || l.every((e) => typeof e === "string"),
          `${nom}() ne peut comparer que des éléments du même type`);
      };

      const natives = {
        affiche: (...args) => { self.sortie(args.map((a) => enTexte(a)).join(" ")); return null; },
        longueur: (x) => {
          if (typeof x === "string") return caracteres(x).length;
          if (Array.isArray(x)) return x.length;
          if (x instanceof Map) return x.size;
          throw execution(`longueur() n'accepte pas un ${nomType(x)}`);
        },
        texte: (x) => enTexte(x),
        nombre: (x) => {
          if (estNombre(x)) return x;
          if (typeof x === "string" && x.trim() !== "" && !Number.isNaN(Number(x.trim()))) return Number(x.trim());
          if (typeof x === "boolean") throw execution("impossible de convertir un booléen en nombre");
          throw execution(`impossible de convertir ${enTexte(x, true)} en nombre`);
        },
        type: (x) => nomType(x),
        intervalle: (a, b = null, pas = 1) => {
          if (b === null) { b = a; a = 0; }
          verifie([a, b, pas].every(estEntier), "intervalle() attend des nombres entiers");
          verifie(pas !== 0, "le pas de intervalle() ne peut pas être 0");
          const r = [];
          if (pas > 0) for (let i = a; i < b; i += pas) r.push(i);
          else for (let i = a; i > b; i += pas) r.push(i);
          return r;
        },
        ajoute: (l, v) => { liste("ajoute", l); l.push(v); return l; },
        retire: (l, position = -1) => {
          liste("retire", l);
          verifie(l.length > 0, "impossible de retirer d'une liste vide");
          verifie(estEntier(position) && position >= -l.length && position < l.length,
            `indice ${enTexte(position)} hors limites (longueur ${l.length})`);
          return l.splice(position < 0 ? l.length + position : position, 1)[0];
        },
        clés: (d) => {
          verifie(d instanceof Map, `clés() attend un dictionnaire, pas un ${nomType(d)}`);
          return [...d.keys()];
        },
        contient: (c, v) => {
          if (typeof c === "string") { texte("contient", v); return c.includes(v); }
          if (Array.isArray(c)) return c.some((e) => egal(e, v));
          if (c instanceof Map) return c.has(v);
          throw execution(`contient() n'accepte pas un ${nomType(c)}`);
        },
        joint: (l, sep = "") => { liste("joint", l); return l.map((e) => enTexte(e)).join(enTexte(sep)); },
        découpe: (t, sep = " ") => {
          texte("découpe", t); texte("découpe", sep);
          verifie(sep !== "", "découpe() : le séparateur ne peut pas être vide");
          return t.split(sep);
        },
        majuscules: (t) => { texte("majuscules", t); return t.toUpperCase(); },
        minuscules: (t) => { texte("minuscules", t); return t.toLowerCase(); },
        arrondi: (x, chiffres = 0) => {
          nombre("arrondi", x);
          verifie(estEntier(chiffres), "arrondi() attend un nombre entier de chiffres");
          return arrondir(x, chiffres);
        },
        racine: (x) => {
          nombre("racine", x);
          verifie(x >= 0, "racine() n'accepte pas un nombre négatif");
          return Math.sqrt(x);
        },
        absolu: (x) => { nombre("absolu", x); return Math.abs(x); },
        hasard: (a, b) => {
          verifie(estEntier(a) && estEntier(b), "hasard() attend deux nombres entiers");
          verifie(a <= b, "hasard(a, b) demande a ≤ b");
          return a + Math.floor(Math.random() * (b - a + 1));
        },
        min: (...a) => {
          const l = a.length === 1 && Array.isArray(a[0]) ? a[0] : a;
          verifie(l.length > 0, "min() a besoin d'au moins une valeur");
          comparables("min", l);
          return l.reduce((x, y) => (y < x ? y : x));
        },
        max: (...a) => {
          const l = a.length === 1 && Array.isArray(a[0]) ? a[0] : a;
          verifie(l.length > 0, "max() a besoin d'au moins une valeur");
          comparables("max", l);
          return l.reduce((x, y) => (y > x ? y : x));
        },
        somme: (l) => {
          liste("somme", l);
          verifie(l.every(estNombre), "somme() n'additionne que des nombres");
          return l.reduce((x, y) => x + y, 0);
        },
        trie: (l) => {
          liste("trie", l);
          comparables("trie", l);
          return [...l].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0));
        },
      };
      natives.cles = natives.clés;
      natives.decoupe = natives.découpe;

      const generateurs = {
        *saisis(question = "") {
          const r = yield { etat: "saisie", question: enTexte(question) };
          return r == null ? "" : String(r);
        },
        *applique(f, l) {
          liste("applique", l);
          const r = [];
          for (const e of l) r.push(yield* self.appeler(f, [e], 0));
          return r;
        },
        *filtre(f, l) {
          liste("filtre", l);
          const r = [];
          for (const e of l) if (estVrai(yield* self.appeler(f, [e], 0))) r.push(e);
          return r;
        },
      };

      for (const [nom, code] of Object.entries(natives)) {
        this.globales.declarer(nom, new Native(nom, code, false));
      }
      for (const [nom, code] of Object.entries(generateurs)) {
        this.globales.declarer(nom, new Native(nom, code, true));
      }
    }

    // Pause régulière pour garder la page réactive.
    *respirer() {
      if (++this.compteur % 2000 === 0 && Date.now() - this.debutTranche > TRANCHE_MS) {
        yield { etat: "pause" };
        this.debutTranche = Date.now();
      }
    }

    *executerProgramme(arbre) {
      let dernier = null;
      try {
        for (const instr of arbre) dernier = yield* this.executer(instr, this.globales);
      } catch (e) {
        if (e instanceof Retour) throw execution("« retourne » utilisé en dehors d'une fonction");
        if (e === ARRET || e === SUITE) throw execution("« arrête » ou « continue » utilisé en dehors d'une boucle");
        if (e instanceof RangeError) {
          this.profondeur = 0;
          throw execution("trop d'appels imbriqués (récursion infinie ?)");
        }
        throw e;
      }
      return dernier;
    }

    *executerBloc(instrs, env) {
      for (const instr of instrs) yield* this.executer(instr, env);
    }

    *boucle(corps, env, preparer) {
      // Renvoie false si « arrête » a été rencontré.
      const portee = new Environnement(env);
      if (preparer) preparer(portee);
      try {
        yield* this.executerBloc(corps, portee);
      } catch (e) {
        if (e === ARRET) return false;
        if (e !== SUITE) throw e;
      }
      return true;
    }

    *executer(n, env) {
      yield* this.respirer();
      switch (n.t) {
        case "ExprInstr": return yield* this.evaluer(n.expression, env);
        case "Declaration": env.declarer(n.nom, yield* this.evaluer(n.valeur, env)); return null;
        case "Affectation": yield* this.affecter(n, env); return null;
        case "Si": {
          const branche = estVrai(yield* this.evaluer(n.condition, env)) ? n.alors : n.sinon;
          yield* this.executerBloc(branche, new Environnement(env));
          return null;
        }
        case "TantQue":
          while (estVrai(yield* this.evaluer(n.condition, env))) {
            if (!(yield* this.boucle(n.corps, env))) break;
            yield* this.respirer();
          }
          return null;
        case "Pour": {
          let it = yield* this.evaluer(n.iterable, env);
          if (it instanceof Map) it = [...it.keys()];
          else if (typeof it === "string") it = caracteres(it);
          else if (Array.isArray(it)) it = [...it];
          else throw execution(`impossible de parcourir un ${nomType(it)}`, n.ligne);
          for (const element of it) {
            if (!(yield* this.boucle(n.corps, env, (p) => p.declarer(n.variable, element)))) break;
            yield* this.respirer();
          }
          return null;
        }
        case "Retourne": throw new Retour(n.valeur === null ? null : yield* this.evaluer(n.valeur, env));
        case "Arrete": throw ARRET;
        case "Continue": throw SUITE;
      }
      throw execution(`instruction inconnue ${n.t}`, n.ligne);
    }

    *affecter(n, env) {
      let valeur = yield* this.evaluer(n.valeur, env);
      if (n.op !== "=") {
        const actuelle = yield* this.evaluer(n.cible, env);
        valeur = this.operation(actuelle, n.op[0], valeur, n.ligne);
      }
      if (n.cible.t === "Variable") { env.modifier(n.cible.nom, valeur, n.ligne); return; }
      const objet = yield* this.evaluer(n.cible.objet, env);
      const cle = yield* this.evaluer(n.cible.indice, env);
      if (Array.isArray(objet)) objet[this.normaliser(this.position(objet, cle, n.ligne), objet.length)] = valeur;
      else if (objet instanceof Map) objet.set(cle, valeur);
      else throw execution(`impossible de modifier un élément d'un ${nomType(objet)}`, n.ligne);
    }

    position(seq, i, ligne) {
      if (!estEntier(i)) throw execution(`un indice doit être un nombre entier, pas un ${nomType(i)}`, ligne);
      if (i < -seq.length || i >= seq.length) {
        throw execution(`indice ${i} hors limites (longueur ${seq.length})`, ligne);
      }
      return i;
    }
    normaliser(i, longueur) { return i < 0 ? longueur + i : i; }

    *evaluer(n, env) {
      switch (n.t) {
        case "Litteral": return n.valeur;
        case "Variable": return env.lire(n.nom, n.ligne);
        case "Logique": {
          const g = yield* this.evaluer(n.gauche, env);
          if (n.op === "et") return estVrai(g) ? yield* this.evaluer(n.droite, env) : g;
          return estVrai(g) ? g : yield* this.evaluer(n.droite, env);
        }
        case "Unaire": {
          const v = yield* this.evaluer(n.operande, env);
          if (n.op === "non") return !estVrai(v);
          if (!estNombre(v)) throw execution(`impossible de rendre négatif un ${nomType(v)}`, n.ligne);
          return v === 0 ? 0 : -v;
        }
        case "Binaire": {
          const g = yield* this.evaluer(n.gauche, env);
          const d = yield* this.evaluer(n.droite, env);
          return this.operation(g, n.op, d, n.ligne);
        }
        case "ListeLit": {
          const r = [];
          for (const e of n.elements) r.push(yield* this.evaluer(e, env));
          return r;
        }
        case "DicoLit": {
          const m = new Map();
          for (const [k, v] of n.paires) {
            const cle = yield* this.evaluer(k, env);
            m.set(cle, yield* this.evaluer(v, env));
          }
          return m;
        }
        case "Indice": {
          const objet = yield* this.evaluer(n.objet, env);
          const cle = yield* this.evaluer(n.indice, env);
          if (typeof objet === "string") {
            const cs = caracteres(objet);
            return cs[this.normaliser(this.position(cs, cle, n.ligne), cs.length)];
          }
          if (Array.isArray(objet)) return objet[this.normaliser(this.position(objet, cle, n.ligne), objet.length)];
          if (objet instanceof Map) {
            if (!objet.has(cle)) throw execution(`la clé ${enTexte(cle, true)} n'existe pas`, n.ligne);
            return objet.get(cle);
          }
          throw execution(`impossible d'indexer un ${nomType(objet)}`, n.ligne);
        }
        case "FonctionLit": return new Fonction(n.nom, n.parametres, n.corps, env);
        case "Appel": {
          const f = yield* this.evaluer(n.fonction, env);
          const args = [];
          for (const a of n.arguments) args.push(yield* this.evaluer(a, env));
          return yield* this.appeler(f, args, n.ligne);
        }
      }
      throw execution(`expression inconnue ${n.t}`, n.ligne);
    }

    *appeler(f, args, ligne) {
      if (f instanceof Native) {
        try {
          const r = f.generateur ? yield* f.code(...args) : f.code(...args);
          return r === undefined ? null : r;
        } catch (e) {
          if (e instanceof Erreur) { if (!e.ligne) e.ligne = ligne || null; throw e; }
          if (e instanceof TypeError) throw execution(`mauvais arguments pour ${f.nom}()`, ligne);
          throw e;
        }
      }
      if (!(f instanceof Fonction)) throw execution(`un ${nomType(f)} n'est pas une fonction`, ligne);
      if (args.length !== f.parametres.length) {
        throw execution(`${f.nom || "la fonction"}() attend ${f.parametres.length} argument(s), ` +
          `mais en a reçu ${args.length}`, ligne);
      }
      this.profondeur++;
      if (this.profondeur > LIMITE_PROFONDEUR) {
        this.profondeur = 0;
        throw execution("trop d'appels imbriqués (récursion infinie ?)", ligne);
      }
      const portee = new Environnement(f.fermeture);
      f.parametres.forEach((p, i) => portee.declarer(p, args[i]));
      try {
        yield* this.executerBloc(f.corps, portee);
      } catch (e) {
        if (e instanceof Retour) return e.valeur;
        if (e === ARRET || e === SUITE) throw execution("« arrête » ou « continue » utilisé en dehors d'une boucle", ligne);
        throw e;
      } finally {
        this.profondeur = Math.max(0, this.profondeur - 1);
      }
      return null;
    }

    operation(a, op, b, ligne) {
      if (op === "==") return egal(a, b);
      if (op === "!=") return !egal(a, b);
      const nombres = estNombre(a) && estNombre(b);
      const textes = typeof a === "string" && typeof b === "string";
      if (op === "+") {
        if (nombres || textes) return a + b;
        if (Array.isArray(a) && Array.isArray(b)) return [...a, ...b];
        if (typeof a === "string" || typeof b === "string") {
          throw execution(`impossible d'ajouter un ${nomType(a)} et un ${nomType(b)} ` +
            "(astuce : utilise texte(…) pour convertir)", ligne);
        }
      } else if (op === "*" && (typeof a === "string" || Array.isArray(a)) && estEntier(b)) {
        if (typeof a === "string") return a.repeat(Math.max(0, b));
        const r = [];
        for (let i = 0; i < b; i++) r.push(...a);
        return r;
      } else if (["<", ">", "<=", ">="].includes(op) && (nombres || textes)) {
        return { "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b }[op];
      } else if (nombres) {
        if (op === "-") return a - b;
        if (op === "*") return a * b;
        if ((op === "/" || op === "%") && b === 0) throw execution("division par zéro", ligne);
        if (op === "/") return a / b;
        if (op === "%") { const r = a - b * Math.floor(a / b); return r === 0 ? 0 : r; } // comme Python
      }
      throw execution(`opération « ${op} » impossible entre un ${nomType(a)} et un ${nomType(b)}`, ligne);
    }
  }

  // ═════════════════════════════════════════════════════════════
  //  5. Lancement pas à pas
  // ═════════════════════════════════════════════════════════════
  function lancer(source, options = {}) {
    const interp = options.interprete || new Interprete(options);
    const arbre = analyser(source); // lève une erreur de syntaxe tout de suite
    interp.debutTranche = Date.now();
    const gen = interp.executerProgramme(arbre);
    let fini = false, resultat = null;
    return {
      interprete: interp,
      suivant(reponse) {
        if (fini) return { etat: "fini", resultat };
        interp.debutTranche = Date.now();
        let r;
        try {
          r = gen.next(reponse);
        } catch (e) {
          fini = true;
          if (e instanceof RangeError) throw execution("trop d'appels imbriqués (récursion infinie ?)");
          throw e;
        }
        if (r.done) { fini = true; resultat = r.value; return { etat: "fini", resultat }; }
        return r.value;
      },
      arreter() { fini = true; try { gen.return(); } catch (_) { /* rien */ } },
    };
  }

  // Exécution d'un seul trait (tests, Node). Les réponses à saisis() viennent de `entrees`.
  function executer(source, options = {}) {
    const entrees = [...(options.entrees || [])];
    const exec = lancer(source, options);
    let r = exec.suivant();
    while (r.etat !== "fini") {
      r = exec.suivant(r.etat === "saisie" ? entrees.shift() ?? "" : undefined);
    }
    return r.resultat;
  }

  const api = {
    Erreur, decouper, analyser, Interprete, lancer, executer, enTexte, nomType,
    MOTS_CLES: [...MOTS_CLES],
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else racine.Plume = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
