// Chiffres clés : cinq constats, recalculés à partir des données chargées.
import { dessin } from '../illustrations.js'
import { FORMES, chiffresCles, dateEnClair, echapper, nom, nombre, pourcent } from '../logique.js'
import { lienExcipient, page } from './gabarit.js'

const COLONNES_FORMES = ['lactose', 'dioxyde_de_titane', 'gelatine']

export function vueChiffres(donnees) {
  const { categories, medicaments, groupesVariables, groupesCompares, meta } = donnees
  const { connus, avecSuivi, parCategorie, caches, parForme } = chiffresCles(medicaments, categories)
  const titane = parCategorie.find((l) => l.categorie.code === 'dioxyde_de_titane')
  const soja = caches.find((l) => l.categorie.code === 'soja')
  const [comprimes] = parForme

  return page(donnees, `
    <div class="cadre titre-page">
      <h1 data-mots>Les excipients en chiffres</h1>
      <p class="chapeau">Ce que disent les compositions officielles de ${nombre(connus)} médicaments. Présent ne veut pas
        dire dangereux : tout dépend de la personne et de la quantité.</p>
    </div>`, `
    ${constat({
      part: groupesVariables / groupesCompares,
      titre: 'des groupes de génériques changent de recette',
      texte: `Dans ${nombre(groupesVariables)} groupes sur ${nombre(groupesCompares)}, au moins un excipient suivi est présent
        chez certains médicaments et pas trouvé chez d’autres. La substance active, elle, est la même.`,
      lien: ['./', 'Chercher un médicament et ses équivalents'],
      image: deuxParts(groupesVariables, groupesCompares),
    })}
    ${constat({
      part: avecSuivi / connus,
      titre: `des médicaments contiennent au moins un des ${categories.length} excipients suivis`,
      texte: `C’est le cas de ${nombre(avecSuivi)} médicaments sur ${nombre(connus)}, soit environ
        ${Math.round(avecSuivi / connus * 4)}\u00a0sur\u00a04.`,
      lien: ['./#excipients', 'Voir les excipients suivis'],
      image: gelules(Math.round(avecSuivi / connus * 4)),
    })}
    ${titane ? constat({
      part: titane.part,
      titre: 'des médicaments contiennent du dioxyde de titane',
      texte: 'Ce colorant blanc est interdit dans les aliments en Europe depuis 2022, mais il reste autorisé dans les médicaments.',
      lien: [lienExcipient('dioxyde_de_titane'), 'En savoir plus sur le dioxyde de titane'],
      image: barres('Part des médicaments qui en contiennent', parCategorie),
    }) : ''}
    ${soja ? constat({
      part: soja.part,
      titre: 'du temps, le soja est caché dans un mélange',
      texte: `Encre, pelliculage, arôme… le RCP le cite à l’intérieur d’un autre ingrédient. Le plus souvent caché :
        ${echapper(nom(caches[0].categorie))}.`,
      lien: [lienExcipient('soja'), 'Les noms du soja à repérer'],
      image: barres('Part des présences où l’excipient est dans un mélange', caches),
    }) : ''}
    ${comprimes?.parts.lactose ? constat({
      part: comprimes.parts.lactose,
      titre: 'des comprimés contiennent du lactose',
      texte: 'La forme du médicament compte beaucoup. Si un excipient pose problème, une autre forme existe parfois : demandez à votre pharmacien.',
      lien: [lienExcipient('lactose'), 'En savoir plus sur le lactose'],
      image: tableauFormes(parForme, categories),
    }) : ''}
    <section class="brume">
      <div class="cadre bloc texte">
        <h2>Comment on a compté</h2>
        <ul>
          <li>Données ANSM du ${dateEnClair(meta.date_jeu_ansm)}, complétées par les RCP de l’EMA. Les chiffres sont
            recalculés à chaque mise à jour.</li>
          <li>On compte des médicaments, pas des boîtes vendues : un produit très utilisé pèse autant qu’un produit rare.</li>
          <li>${nombre(medicaments.length - connus)} médicaments à la composition incomplète sont laissés de côté dans les
            pourcentages de médicaments.</li>
          <li>Un excipient compte comme présent s’il est cité seul, dans un mélange, en traces possibles ou signalé par l’ANSM.</li>
          <li>La forme (comprimé, gélule…) est déduite du nom du médicament. Les autres formes et les noms ambigus ne sont pas dans le tableau.</li>
        </ul>
        <p>Les données sont ouvertes : <a href="https://github.com/Abd2k27/Excipedia" target="_blank" rel="noopener noreferrer">vérifier ou réutiliser ces chiffres</a>.</p>
      </div>
    </section>`)
}

function constat({ part, titre, texte, lien: [adresse, libelle], image }) {
  return `
    <section class="constat-cle">
      <div class="cadre">
        <div data-apparait>
          <h2><span class="grand-chiffre"><span data-compteur="${Math.round(part * 100)}">${Math.round(part * 100)}</span>\u00a0%</span> ${titre}</h2>
          <p>${texte}</p>
          <a href="${adresse}" data-lien>${libelle}</a>
        </div>
        <div class="image-cle" data-apparait>${image}</div>
      </div>
    </section>`
}

function deuxParts(variables, total) {
  return `
    <div class="deux-parts" aria-hidden="true"><span style="flex: ${variables}"></span><span style="flex: ${total - variables}"></span></div>
    <ul class="deux-parts-legende">
      <li><strong>${nombre(variables)}</strong>la recette change</li>
      <li><strong>${nombre(total - variables)}</strong>pas de différence trouvée</li>
    </ul>`
}

function gelules(pleines) {
  const une = (pleine) => `<svg viewBox="0 0 60 120" class="${pleine ? 'pleine' : ''}"><path d="M4 60V30A26 26 0 0 1 56 30V60Z"></path><path d="M4 63V90A26 26 0 0 0 56 90V63Z"></path></svg>`
  return `<div class="gelules" role="img" aria-label="${pleines} gélules sur 4 sont colorées">${[0, 1, 2, 3].map((i) => une(i < pleines)).join('')}</div>`
}

// Un vrai tableau : la valeur est écrite, la barre ne fait que l'illustrer. L'échelle va de 0 à 100 %.
function barres(legende, lignes) {
  return `
    <table class="barres">
      <caption>${legende}</caption>
      <thead><tr><th scope="col" colspan="2">Excipient</th><th scope="col">Part</th><th scope="col">Médicaments</th></tr></thead>
      <tbody>
        ${lignes.map(({ categorie, part, n }) => `
          <tr>
            <th scope="row"><a href="${lienExcipient(categorie.code)}" data-lien>${dessin(categorie.code, 28)}${echapper(categorie.libelle)}</a></th>
            <td class="barre-case" aria-hidden="true"><span class="barre-piste"><span style="width: ${(part * 100).toFixed(1)}%"></span></span></td>
            <td class="barre-part">${echapper(pourcent(part))}</td>
            <td class="barre-nombre">${nombre(n)}</td>
          </tr>`).join('')}
      </tbody>
    </table>`
}

function tableauFormes(formes, categories) {
  const colonnes = COLONNES_FORMES.map((code) => categories.find((c) => c.code === code)).filter(Boolean)
  return `
    <table class="face formes">
      <caption>Part des médicaments qui en contiennent, selon la forme</caption>
      <thead><tr><th scope="col">Forme</th>${colonnes.map((c) => `<th scope="col">${echapper(c.libelle)}</th>`).join('')}</tr></thead>
      <tbody>
        ${formes.map((f) => `
          <tr><th scope="row">${FORMES[f.forme].libelle}<small>${nombre(f.n)} médicaments</small></th>
            ${colonnes.map((c) => `<td>${echapper(pourcent(f.parts[c.code]))}</td>`).join('')}</tr>`).join('')}
      </tbody>
    </table>`
}
