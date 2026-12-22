// La mascotte du pied de page : elle suit la souris du regard, cligne des yeux, et saute quand on la touche.
import { CatmullRomCurve3, Group, Mesh, SphereGeometry, TubeGeometry, Vector3 } from 'three'
import { BRUN, coque, creerScene, ENCRE, matiere, ressort, ROSE } from './scene.js'

const SAUT = 0.85 // secondes

export async function creer(surPanne) {
  const { scene, toile, animer } = creerScene(9.3, surPanne)

  const corps = new Group()
  const forme = (options, couleur) => new Mesh(coque({ rayon: 1, epaisseur: 0.05, ...options }).rotateZ(Math.PI / 2), matiere(couleur))
  corps.add(forme({ fond: 0.82, bord: 0 }, BRUN), forme({ fond: -0.82, bord: 0 }, ROSE))

  const encre = matiere(ENCRE, { roughness: 0.25 })
  const surface = (x) => Math.sqrt(1 - x * x)
  const yeux = [-0.39, 0.39].map((x) => {
    const oeil = new Mesh(new SphereGeometry(0.15, 24, 18), encre)
    oeil.position.set(x, -0.4, surface(x))
    oeil.rotation.y = Math.asin(x)
    corps.add(oeil)
    return oeil
  })
  const levres = Array.from({ length: 13 }, (_, i) => {
    const x = -0.36 + i * 0.06
    return new Vector3(x, -0.86 + (x / 0.36) ** 2 * 0.24, surface(x) + 0.005)
  })
  corps.add(new Mesh(new TubeGeometry(new CatmullRomCurve3(levres), 40, 0.055, 10), encre))
  for (const bout of [levres[0], levres.at(-1)]) {
    const rond = new Mesh(new SphereGeometry(0.055, 12, 10), encre)
    rond.position.copy(bout)
    corps.add(rond)
  }

  const pose = new Group()
  pose.rotation.z = -0.24
  pose.add(corps)
  scene.add(pose)

  // La souris, de -1 à 1 autour de la mascotte ; rien tant qu'elle n'a pas bougé.
  let souris = null
  addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch' || !toile.isConnected) return
    const cadre = toile.getBoundingClientRect()
    souris = {
      x: (e.clientX - cadre.left - cadre.width / 2) / innerWidth * 2,
      y: (e.clientY - cadre.top - cadre.height / 2) / innerHeight * 2,
    }
  }, { passive: true })

  const cap = { valeur: 0, vitesse: 0 }
  const tangage = { valeur: 0, vitesse: 0 }
  const souplesse = { valeur: 1, vitesse: 0 }
  let saut = null
  let clin = 2

  animer((duree, temps) => {
    const vise = souris ?? { x: Math.sin(temps * 0.7) * 0.5, y: Math.sin(temps * 0.45) * 0.15 }
    const borne = (v) => Math.max(-1, Math.min(1, v))
    let tour = 0
    let hauteur = Math.sin(temps * 1.25) * 0.12

    if (saut !== null) {
      saut += duree / SAUT
      if (saut >= 1) {
        saut = null
        souplesse.vitesse = -4 // elle s'écrase un peu en retombant
      } else {
        hauteur += 4 * saut * (1 - saut) * 1.7
        tour = (1 - Math.cos(saut * Math.PI)) * Math.PI
      }
    }
    corps.rotation.y = ressort(cap, borne(vise.x * 1.4) * 0.75, duree, 60, 12) + tour
    corps.rotation.x = ressort(tangage, borne(vise.y * 1.2) * 0.4, duree, 60, 12)
    pose.position.y = hauteur
    const s = ressort(souplesse, 1, duree, 260, 13)
    corps.scale.set(1 / Math.sqrt(s), s, 1 / Math.sqrt(s))

    clin -= duree
    if (clin < -0.16) clin = 2 + Math.random() * 3.5
    const paupiere = clin < 0 ? Math.max(0.1, Math.abs(clin + 0.08) / 0.08) : 1
    yeux.forEach((oeil) => oeil.scale.set(1, paupiere, 0.5))
  })

  let bouton
  return {
    monter(ici) {
      bouton = document.createElement('button')
      bouton.type = 'button'
      bouton.className = 'relief-mascotte'
      bouton.setAttribute('aria-label', 'Faire sauter la mascotte')
      bouton.append(toile)
      bouton.addEventListener('click', () => { saut ??= 0 })
      ici.append(bouton)
      ici.classList.add('en-relief')
    },
    demonter() {
      bouton?.parentElement?.classList.remove('en-relief')
      bouton?.remove()
    },
  }
}
