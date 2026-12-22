// Accès aux données : les fichiers Parquet de la dernière Release, lus par DuckDB-WASM.
// Les listes utiles partout sont gardées en mémoire ; le reste est lu à la demande.
import * as duckdb from '@duckdb/duckdb-wasm'
import { initDuckDB } from './db/duckdb.js'
import { VERSION_FORMAT, normaliser } from './logique.js'

const TABLES = [
  'medicaments', 'presences', 'excipients', 'membres', 'groupes',
  'categories', 'comparaisons', 'declarations_ansm',
]

export async function chargerDonnees() {
  // Dossier des données, relatif à l'adresse de publication (/Excipedia/ sur GitHub Pages).
  // Adresse complète : DuckDB-WASM charge les fichiers depuis un worker.
  const dossier = new URL(import.meta.env.BASE_URL + 'donnees/', location.href).href

  const meta = await (await fetch(dossier + 'meta.json')).json()
  if (meta.version_format !== VERSION_FORMAT) {
    throw new Error(`Format de données ${meta.version_format} inconnu : le site attend le format ${VERSION_FORMAT}.`)
  }

  const { db, conn } = await initDuckDB()
  for (const table of TABLES) {
    const fichier = `${table}.parquet`
    await db.registerFileURL(fichier, dossier + fichier, duckdb.DuckDBDataProtocol.HTTP, false)
    await conn.query(`CREATE VIEW ${table} AS SELECT * FROM read_parquet('${fichier}')`)
  }

  // Une seule connexion : les requêtes passent l'une après l'autre.
  let file = Promise.resolve()
  function lire(sql, ...parametres) {
    const suite = file.then(async () => {
      const requete = await conn.prepare(sql)
      try {
        return (await requete.query(...parametres)).toArray().map((ligne) => ligne.toJSON())
      } finally {
        await requete.close()
      }
    })
    file = suite.catch(() => {})
    return suite
  }

  const categories = await lire('SELECT code, libelle, note FROM categories ORDER BY ordre')
  const medicaments = await lire('SELECT * FROM medicaments ORDER BY denomination')
  const parCis = new Map()
  for (const medicament of medicaments) {
    medicament.recherche = normaliser(`${medicament.denomination} ${medicament.titulaire ?? ''}`)
    medicament.presences = new Map()
    parCis.set(medicament.cis, medicament)
  }

  for (const { cis, categorie, presence, libelles } of await lire(
    'SELECT cis, categorie, presence, libelles FROM presences')) {
    parCis.get(cis)?.presences.set(categorie, { presence, libelles })
  }

  // Composition incomplète : la déclaration de l'ANSM est tout ce qu'on sait. On la garde, sinon un
  // médicament qui contient du lactose passerait pour simplement « inconnu ».
  for (const { cis, categorie, libelles } of await lire(`
    SELECT d.cis, d.categorie, string_agg(d.libelle, ' ; ') AS libelles
    FROM declarations_ansm d JOIN medicaments m USING (cis)
    WHERE m.source_composition NOT IN ('ansm', 'ema') AND d.categorie IS NOT NULL AND d.categorie <> ''
    GROUP BY ALL`)) {
    const { presences } = parCis.get(cis)
    if (!presences.has(categorie)) presences.set(categorie, { presence: 'ansm_seulement', libelles })
  }

  // Après les déclarations de l'ANSM : les totaux doivent être ceux des listes affichées.
  const nombres = new Map()
  for (const { presences } of medicaments) {
    for (const code of presences.keys()) nombres.set(code, (nombres.get(code) ?? 0) + 1)
  }

  const [{ n: groupesVariables }] = await lire(
    "SELECT count(DISTINCT code_groupe)::INTEGER AS n FROM comparaisons WHERE statut = 'variable'")

  // Même règle que docs/resultats.md : il faut deux compositions connues pour comparer.
  const [{ n: groupesCompares }] = await lire(`
    SELECT count(*)::INTEGER AS n FROM (
      SELECT code_groupe FROM membres JOIN medicaments USING (cis)
      WHERE source_composition IN ('ansm', 'ema')
      GROUP BY code_groupe HAVING count(*) >= 2)`)

  const composition = (cis) => lire(`
    SELECT partie, libelle, numero_e, "precision", contenu_dans, trace
    FROM excipients WHERE cis = ? ORDER BY ordre`, cis)

  const groupesDe = (cis) => lire(`
    SELECT g.code_groupe, g.libelle, g.comparable, m.role
    FROM membres m JOIN groupes g USING (code_groupe)
    WHERE m.cis = ? ORDER BY g.code_groupe::INTEGER`, cis)

  async function groupe(code) {
    const [trouve] = await lire('SELECT code_groupe, libelle FROM groupes WHERE code_groupe = ?', code)
    if (!trouve) return null
    const lignes = await lire('SELECT cis, role FROM membres WHERE code_groupe = ?', code)
    return {
      ...trouve,
      membres: lignes.filter((l) => parCis.has(l.cis)).map((l) => ({ ...parCis.get(l.cis), role: l.role })),
    }
  }

  // Les noms relevés pour une catégorie, avec leur précision, et ce que deviennent les groupes de génériques.
  async function excipient(code) {
    const lignes = await lire(`
      WITH noms AS (
        SELECT cis, trim(unnest(string_split(libelles, ';'))) AS libelle
        FROM presences WHERE categorie = ? AND preuve <> 'ansm'
      ), precisions AS (
        SELECT cis, lower(trim(libelle)) AS cle, min("precision") AS "precision" FROM excipients GROUP BY ALL
      )
      SELECT n.cis, n.libelle, p."precision"
      FROM noms n LEFT JOIN precisions p ON p.cis = n.cis AND p.cle = lower(n.libelle)`, code)
    const [{ groupes, avecChoix }] = await lire(`
      SELECT count(*)::INTEGER AS groupes,
        (count(*) FILTER (WHERE sans_disponibles > 0))::INTEGER AS "avecChoix"
      FROM comparaisons WHERE categorie = ? AND avec > 0`, code)
    return { lignes, groupes, groupesAvecChoix: avecChoix }
  }

  return { meta, categories, medicaments, parCis, nombres, groupesVariables, groupesCompares, composition, groupesDe, groupe, excipient }
}
