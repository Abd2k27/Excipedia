// Le schéma animé du pipeline Dagster (excipedia/definitions.py), pour la page « À propos ».
// Tous les assets y sont, mais seulement les liens principaux, pour rester lisible.

const LARGEUR = 460
const HAUTEUR = 664

// nom de l'asset : [texte affiché, x, y, étape du récit]
const ASSETS = {
  jeu_ansm: ['Jeu ANSM', 125, 106, 1],
  documents_ema: ['Index EMA', 335, 106, 1],
  rcp_bruts: ['RCP de l’ANSM', 125, 172, 1],
  rcp_ema: ['RCP de l’EMA', 335, 172, 1],
  sections_61: ['6.1 de l’ANSM', 125, 238, 2],
  sections_61_ema: ['6.1 de l’EMA', 335, 238, 2],
  excipients_bruts: ['Excipients', 125, 304, 3],
  medicaments: ['Médicaments', 335, 304, 3],
  excipients_classes: ['Catégories', 84, 370, 4],
  excipients_effet_notoire: ['Alertes ANSM', 230, 370, 4],
  groupes_generiques: ['Groupes', 376, 370, 5],
  concordance_ansm: ['Concordance', 157, 436, 5],
  comparaison_groupes: ['Comparaison', 266, 502, 5],
  publication: ['Publication', 157, 568, 6],
  resultats: ['Résultats', 335, 568, 6],
}
// Hors de Dagster : d'où viennent les données, et où elles arrivent.
const DEHORS = {
  ansm: ['ANSM', 125, 26, 0],
  ema: ['EMA', 335, 26, 0],
  site: ['Excipedia', 157, 640, 6],
}
const LIENS = [
  ['ansm', 'jeu_ansm'], ['ema', 'documents_ema'], ['jeu_ansm', 'rcp_bruts'], ['jeu_ansm', 'rcp_ema'], ['documents_ema', 'rcp_ema'],
  ['rcp_bruts', 'sections_61'], ['rcp_ema', 'sections_61_ema'],
  ['sections_61', 'excipients_bruts'], ['sections_61_ema', 'excipients_bruts'], ['sections_61', 'medicaments'], ['sections_61_ema', 'medicaments'],
  ['excipients_bruts', 'excipients_classes'], ['medicaments', 'excipients_effet_notoire'], ['medicaments', 'groupes_generiques'],
  ['excipients_classes', 'concordance_ansm'], ['excipients_effet_notoire', 'concordance_ansm'],
  ['concordance_ansm', 'comparaison_groupes'], ['groupes_generiques', 'comparaison_groupes'],
  ['comparaison_groupes', 'publication'], ['comparaison_groupes', 'resultats'], ['publication', 'site'],
]
const NOEUDS = { ...ASSETS, ...DEHORS }
const DEMI = 19 // demi-hauteur d'une case

export const DERNIERE_ETAPE = 6
export const assetsDe = (etape) => Object.keys(ASSETS).filter((nom) => ASSETS[nom][3] === etape)

export function schemaPipeline() {
  const liens = LIENS.map(([de, vers], rang) => {
    const [, x1, haut] = NOEUDS[de]
    const [, x2, bas, etape] = NOEUDS[vers]
    const y1 = haut + DEMI
    const y2 = bas - DEMI
    const milieu = (y1 + y2) / 2
    const trace = `M${x1} ${y1}C${x1} ${milieu} ${x2} ${milieu} ${x2} ${y2}`
    // Deux billes par lien, décalées : le flux ne s'arrête jamais.
    const billes = [0, 1].map((i) => `<circle class="bille${(rang + i) % 3 ? '' : ' jaune'}" r="4.500" style="offset-path: path('${trace}'); --d: ${((rang * 0.37 + i * 0.9) % 1.8).toFixed(2)}s"></circle>`).join('')
    return `<g data-e="${etape}"><path class="lien" d="${trace}"></path>${billes}</g>`
  }).join('')

  const cases = Object.entries(ASSETS).map(([, [texte, x, y, etape]]) => `
    <g class="asset" data-e="${etape}" transform="translate(${x} ${y})">
      <rect x="-67" y="-19" width="134" height="38" rx="11"></rect>
      <circle class="temoin" cx="-50" cy="0" r="7"></circle>
      <path class="coche" d="M-53.500 0L-51 2.800L-46.500 -2.800"></path>
      <text x="-37" y="4.500">${texte}</text>
    </g>`).join('')

  const dehors = Object.values(DEHORS).map(([texte, x, y, etape]) => `
    <g class="dehors" data-e="${etape}" transform="translate(${x} ${y})">
      <rect x="-58" y="-19" width="116" height="38" rx="19"></rect><text y="5" text-anchor="middle">${texte}</text>
    </g>`).join('')

  return `
    <svg class="schema" viewBox="0 0 ${LARGEUR} ${HAUTEUR}" role="img" aria-label="Schéma du pipeline Dagster : des données de l’ANSM et de l’EMA jusqu’au site, en ${Object.keys(ASSETS).length} étapes. Le détail est écrit à côté.">
      <rect class="atelier" x="5" y="62" width="450" height="540" rx="26"></rect>
      <text class="atelier-nom" x="230" y="84" text-anchor="middle">Dagster</text>
      ${liens}${dehors}${cases}
    </svg>`
}

// Le schéma s'allume au fil de la lecture, ou d'un bout à l'autre avec le bouton.
export function activerPipeline(racine) {
  const flux = racine.querySelector('.flux')
  const bouton = flux.querySelector('button')
  const reperes = [...flux.querySelectorAll('[data-e]')]
  const etapes = [...racine.querySelectorAll('.etape')]
  const calme = matchMedia('(prefers-reduced-motion: reduce)').matches
  const empile = matchMedia('(max-width: 1000px)').matches // schéma au-dessus du texte, pas à côté
  let lue = 1
  let minuterie

  function montrer(n) {
    for (const r of reperes) {
      const e = Number(r.dataset.e)
      r.classList.toggle('fait', e < n)
      r.classList.toggle('en-cours', e === n && e > 0)
    }
  }

  function lancer() {
    clearInterval(minuterie)
    if (calme) {
      montrer(DERNIERE_ETAPE + 1)
      return
    }
    let n = 0
    montrer(n)
    bouton.disabled = true
    minuterie = setInterval(() => {
      montrer(++n)
      if (n <= DERNIERE_ETAPE && flux.isConnected) return
      clearInterval(minuterie)
      minuterie = null
      bouton.disabled = false
    }, 1000)
  }
  bouton.addEventListener('click', lancer)

  if (empile) {
    montrer(DERNIERE_ETAPE + 1)
    if (calme) return
    const arrivee = new IntersectionObserver(([{ isIntersecting }]) => {
      if (!isIntersecting) return
      arrivee.disconnect()
      lancer()
    }, { threshold: 0.4 })
    arrivee.observe(flux)
    return
  }

  montrer(lue)
  const lecture = new IntersectionObserver((entrees) => {
    for (const { isIntersecting, target } of entrees) if (isIntersecting) lue = etapes.indexOf(target) + 1
    if (!minuterie) montrer(lue)
  }, { rootMargin: '-45% 0px -50% 0px' })
  etapes.forEach((e) => lecture.observe(e))
}
