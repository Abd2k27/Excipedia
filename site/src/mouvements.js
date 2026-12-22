// Mouvements liés au défilement. Le texte est toujours dans la page : sans JavaScript d'animation, ou avec
// « réduire les animations », tout s'affiche directement.
import { nombre } from './logique.js'

const calme = matchMedia('(prefers-reduced-motion: reduce)')
const borner = (x, min, max) => Math.min(max, Math.max(min, x))

let observateur
let gelule

export function activerMouvements(racine, nouvellePage) {
  observateur?.disconnect()
  gelule = racine.querySelector('.gelule')
  placerGelule()
  marquerBarre()

  if (!nouvellePage || calme.matches) return

  racine.querySelectorAll('[data-mots]').forEach(decouper)

  // Les éléments d'une même rangée arrivent l'un après l'autre.
  racine.querySelectorAll('[data-apparait]').forEach((element) => {
    const rang = [...element.parentElement.children].indexOf(element)
    element.style.setProperty('--delai', `${Math.min(rang % 4, 3) * 90}ms`)
  })

  observateur = new IntersectionObserver((entrees) => {
    for (const { isIntersecting, target } of entrees) {
      if (!isIntersecting) continue
      observateur.unobserve(target)
      target.classList.add('vu')
      const compteur = target.querySelector('[data-compteur]')
      if (compteur) compter(compteur)
    }
  }, { rootMargin: '0px 0px -8% 0px' })

  racine.querySelectorAll('[data-apparait], [data-mots]').forEach((element) => {
    element.classList.add('attend')
    observateur.observe(element)
  })
}

// Chaque mot sort du flou à son tour. Les espaces restent entre les mots : la lecture d'écran ne change pas.
function decouper(titre) {
  let rang = 0
  for (const noeud of [...titre.childNodes]) {
    if (noeud.nodeType !== Node.TEXT_NODE) {
      noeud.classList.add('mot')
      noeud.style.setProperty('--rang', rang++)
      continue
    }
    const morceaux = noeud.data.split(/( +|\n+)/).filter(Boolean).map((texte) => {
      if (!texte.trim()) return ' '
      const mot = document.createElement('span')
      mot.className = 'mot'
      mot.style.setProperty('--rang', rang++)
      mot.textContent = texte
      return mot
    })
    noeud.replaceWith(...morceaux)
  }
}

function compter(element) {
  const fin = Number(element.dataset.compteur)
  const debut = performance.now()
  const duree = 1200
  function etape(maintenant) {
    const t = borner((maintenant - debut) / duree, 0, 1)
    element.textContent = nombre(Math.round(fin * (1 - (1 - t) ** 3)))
    if (t < 1) requestAnimationFrame(etape)
  }
  requestAnimationFrame(etape)
}

// La gélule s'ouvre à mesure qu'elle monte dans l'écran : 0 fermée, 1 ouverte, au-delà les grains s'échappent.
function placerGelule() {
  if (!gelule) return
  const { top } = gelule.getBoundingClientRect()
  const avancee = calme.matches ? 1 : borner((innerHeight - top) / innerHeight * 1.45, 0.3, 1.6)
  gelule.style.setProperty('--ouverture', avancee.toFixed(3))
}

function marquerBarre() {
  document.querySelector('.barre-fixe')?.classList.toggle('defilee', scrollY > 24)
}

let demande = false
function suivre() {
  if (demande) return
  demande = true
  requestAnimationFrame(() => {
    demande = false
    placerGelule()
    marquerBarre()
  })
}
addEventListener('scroll', suivre, { passive: true })
addEventListener('resize', suivre)
calme.addEventListener('change', suivre)
