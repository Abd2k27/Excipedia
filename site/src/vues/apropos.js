import { dessin } from '../illustrations.js'
import { compositionConnue, dateEnClair, echapper, nombre } from '../logique.js'
import { MOPRAL } from './accueil.js'
import { lienExcipient, lienFiche, page } from './gabarit.js'
import { assetsDe, schemaPipeline } from './pipeline.js'

const lienExterne = (adresse, texte) => `<a href="${adresse}" target="_blank" rel="noopener noreferrer">${texte}</a>`

// Repris de excipedia/definitions.py : à changer si un contrôle est ajouté ou retiré.
const NOMBRE_CONTROLES = 16
const CONTROLES = [
  'Le format des données de l’ANSM et de l’EMA n’a pas changé',
  'Presque tous les documents sont bien téléchargés',
  'La section 6.1 est trouvée et bien découpée',
  'Chaque médicament est rattaché à un groupe',
  'Les alertes de l’ANSM sont retrouvées',
  'Rien ne baisse d’un coup depuis la dernière fois',
]

const SOURCES = [
  ['ANSM', 'Agence française du médicament. Son jeu de données ouvert donne les médicaments, les groupes de génériques et les documents officiels.', 'https://www.data.gouv.fr/datasets/ansm-open-data'],
  ['EMA', 'Agence européenne des médicaments. Elle publie les documents des médicaments autorisés dans toute l’Europe.', 'https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format'],
]
const OUTILS = [
  ['Dagster', 'Le chef d’orchestre : il lance chaque étape dans le bon ordre et la contrôle.', 'https://dagster.io'],
  ['Python', 'Lit les documents, découpe les listes et classe les excipients.', 'https://www.python.org'],
  ['GitHub Actions', 'Le réveil : il démarre le tout chaque lundi, puis met le site à jour.', 'https://github.com/Abd2k27/Excipedia/actions'],
  ['Parquet', 'Le format des fichiers publiés : petits, et lisibles par beaucoup d’outils.', 'https://parquet.apache.org'],
  ['DuckDB', 'Une base de données qui tourne dans votre navigateur et lit ces fichiers.', 'https://duckdb.org'],
  ['Three.js', 'Dessine la gélule et la mascotte en 3D.', 'https://threejs.org'],
]

export async function vueAPropos(donnees) {
  const { medicaments, meta, categories, parCis, groupesVariables, groupesCompares } = donnees
  const ansm = medicaments.filter((m) => m.source_composition === 'ansm').length
  const ema = medicaments.filter((m) => m.source_composition === 'ema').length
  const mopral = parCis.get(MOPRAL)
  // L'exemple n'est montré que si les données le permettent encore.
  const composition = mopral && compositionConnue(mopral) ? await donnees.composition(MOPRAL) : []

  const etapes = [
    ['On récupère', `Dagster télécharge le jeu de données de l’ANSM, puis le RCP de chaque médicament : le document officiel
      destiné aux professionnels de santé. S’il manque, il prend celui de l’EMA. Ce qui n’a pas changé n’est pas retéléchargé.`,
    `<div class="recolte">
      <p><strong>${nombre(ansm)}</strong>compositions lues dans les RCP de l’ANSM</p>
      <p><strong>${nombre(ema)}</strong>dans ceux de l’EMA</p>
    </div>`],
    ['On lit', 'Un RCP fait des pages et des pages. Une seule partie nous intéresse : la section 6.1, « Liste des excipients ».',
      `<div class="document" aria-hidden="true">${[80, 95, 60].map(ligne).join('')}<p>6.1 Liste des excipients</p>${[90, 70].map(ligne).join('')}<span class="loupe"></span></div>`],
    ['On découpe', `La liste est un long texte. Elle est coupée excipient par excipient, en gardant les mélanges : ici, l’encre
      de MOPRAL a sa propre recette.`, composition.length ? decoupe(composition) : ''],
    ['On classe', `Chaque nom est cherché dans un dictionnaire de ${categories.length} catégories. C’est là que la lécithine de
      soja, cachée dans l’encre, est repérée.`, composition.length ? classement(mopral, categories) : ''],
    ['On vérifie et on compare', `Dagster passe ${NOMBRE_CONTROLES} contrôles, dont ceux-ci. Si un contrôle bloquant échoue, rien
      n’est publié. Puis les médicaments d’un même groupe sont comparés : la recette change dans ${nombre(groupesVariables)}
      groupes sur ${nombre(groupesCompares)}.`,
    `<ul class="controles">${CONTROLES.map((c, i) => `<li style="--i: ${i}">${c}</li>`).join('')}</ul>`],
    ['On publie', `Les fichiers sont mis en ligne, ouverts à tous. Le site les lit directement dans votre navigateur, avec DuckDB.`,
      `<div class="recolte">
        <p><strong>${nombre(meta.lignes.medicaments)}</strong>médicaments</p>
        <p><strong>${nombre(meta.lignes.excipients)}</strong>lignes d’excipients</p>
      </div>
      ${mopral ? `<a href="${lienFiche(MOPRAL)}" data-lien>Voir le résultat pour MOPRAL</a>` : ''}`],
  ]

  return page(donnees, `
    <div class="cadre titre-page">
      <h1 data-mots>Du document officiel à votre écran</h1>
      <p class="chapeau">Deux génériques ont la même substance active, mais leurs excipients peuvent différer. Excipedia lit les
        documents officiels pour montrer ces différences. Voici comment.</p>
    </div>`, `
    <section class="cadre voyage">
      <div class="flux">
        ${schemaPipeline()}
        <p><button type="button" class="pastille">Lancer le pipeline</button><span>Seuls les liens principaux sont dessinés.</span></p>
      </div>
      <div>
        <h2 data-mots>Un pipeline, six étapes</h2>
        <p class="voyage-intro">Un pipeline est une chaîne d’étapes automatiques. Dagster en est le chef d’orchestre, du premier
          téléchargement à la publication. Suivons un médicament : MOPRAL 20 mg.</p>
        <ol class="etapes">
          ${etapes.map(([titre, texte, image], i) => `
            <li class="etape">
              <h3>${titre}</h3>
              <p>${texte}</p>
              ${image ? `<div class="etape-image" data-apparait>${image}</div>` : ''}
              <p class="assets">Dans Dagster : ${assetsDe(i + 1).map((a) => `<code>${a}</code>`).join(' ')}</p>
            </li>`).join('')}
        </ol>
      </div>
    </section>
    <section class="brume">
      <div class="cadre bloc">
        <div class="titre-centre">
          <h2 data-mots>Et chaque lundi, on recommence</h2>
          <p data-apparait>Personne n’a besoin d’appuyer sur un bouton. Les données affichées viennent du jeu ANSM du
            ${dateEnClair(meta.date_jeu_ansm)}.</p>
        </div>
        <ol class="boucle">
          ${[
            ['Lundi matin', 'GitHub Actions se réveille et regarde si l’ANSM a publié du nouveau.'],
            ['Du nouveau ?', 'Sinon, il s’arrête là. Si oui, il lance Dagster.'],
            ['Dagster travaille', 'Les six étapes s’enchaînent, avec leurs contrôles.'],
            ['Le site se met à jour', 'Il prend les derniers fichiers publiés.'],
          ].map(([t, p]) => `<li data-apparait><h3>${t}</h3><p>${p}</p></li>`).join('')}
        </ol>
      </div>
    </section>
    <section class="cadre bloc">
      <h2 data-mots>Les sources et les outils</h2>
      <div class="provenance">
        ${[['Les sources', SOURCES], ['Les outils', OUTILS]].map(([titre, liste]) => `
          <div><h3>${titre}</h3>
          <dl>${liste.map(([n, role, adresse]) => `<div><dt>${lienExterne(adresse, n)}</dt><dd>${role}</dd></div>`).join('')}</dl></div>`).join('')}
      </div>
      <p>Ni l’ANSM ni l’EMA n’approuvent Excipedia. Le code et les données sont ouverts, sur
        ${lienExterne('https://github.com/Abd2k27/Excipedia', 'GitHub')}.</p>
    </section>
    <section class="creme">
      <div class="cadre bloc texte">
        <h2>Peut-on s’y fier ?</h2>
        <p>Nous avons relu à la main 60 RCP tirés au hasard. Un excipient suivi y était présent 69 fois : le pipeline l’a vu à chaque
          fois, sans en ajouter. C’est un bon signe, pas une preuve pour tous les médicaments, et aucun pharmacien n’a encore relu le site.</p>
        <h2>Que veut dire « non trouvé » ?</h2>
        <p>L’excipient n’a pas été trouvé dans les documents officiels lus. Ce n’est jamais une garantie d’absence.
          En cas d’allergie, d’intolérance ou de doute, le RCP officiel et l’avis d’un professionnel de santé restent
          les références.</p>
        <h2>Que devient ma liste d’excipients ?</h2>
        <p>Elle est enregistrée dans votre navigateur et n’en sort pas.</p>
      </div>
    </section>`)
}

const ligne = (largeur) => `<i style="width: ${largeur}%"></i>`

function decoupe(composition) {
  const puce = ({ libelle }, i) => `<li style="--i: ${i}">${echapper(libelle)}</li>`
  const melanges = new Set(composition.map((l) => l.contenu_dans).filter(Boolean))
  return `
    <ul class="puces">
      ${composition.filter((l) => !l.contenu_dans).map((l, i) => {
        if (!melanges.has(l.libelle)) return puce(l, i)
        const dedans = composition.filter((d) => d.contenu_dans === l.libelle)
        return `<li class="melange" style="--i: ${i}">${echapper(l.libelle)}<ul>${dedans.map((d, j) => puce(d, i + j)).join('')}</ul></li>`
      }).join('')}
    </ul>`
}

function classement(medicament, categories) {
  return `
    <ul class="classement">
      ${categories.filter((c) => medicament.presences.has(c.code)).map((c, i) => `
        <li style="--i: ${i}"><span>${echapper(medicament.presences.get(c.code).libelles)}</span><span class="fil" aria-hidden="true"></span>
          <a href="${lienExcipient(c.code)}" data-lien>${dessin(c.code, 34)}${echapper(c.libelle)}</a></li>`).join('')}
    </ul>`
}
