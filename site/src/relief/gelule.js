// La gélule de l'accueil : on la tourne, on l'ouvre, et chaque partie renvoie à son excipient.
import { Color, CylinderGeometry, Group, Mesh, MeshBasicMaterial, Quaternion, Raycaster, SphereGeometry, Vector2, Vector3, Euler } from 'three'
import { lienExcipient } from '../vues/gabarit.js'
import { BRUN, coque, creerScene, ENCRE, image, matiere, ressort, ROSE } from './scene.js'

// Mêmes textes que le dessin (illustrations.js).
const ETIQUETTES = {
  soja: 'Soja, caché dans<br>l’encre du nom',
  dioxyde_de_titane: 'Dioxyde de titane',
  lactose: 'Lactose, en jaune',
  gelatine: 'Gélatine, dans l’enveloppe',
}
const RAYON_GRAIN = 0.23
// Où se posent les grains quand la gélule est ouverte ; `true` : jaune, le lactose.
const GRAINS = [
  [-0.35, 0.42, 0.1], [-0.18, 0.23, 0.35, true], [-0.58, -0.03, -0.3], [0.25, 0.53, -0.2], [0.25, -0.03, 0.4, true],
  [-0.22, -0.33, 0.15], [0.65, 0.23, 0.1], [0.65, -0.33, -0.25], [-0.12, -0.62, 0.45, true], [0.42, -0.66, 0.1],
  [-0.18, 0.73, -0.15, true], [0.65, 0.77, 0.2], [0.02, 0.1, -0.55], [0.35, 0.25, 0.7],
]
const REPOS = new Quaternion().setFromEuler(new Euler(0.12, -0.3, 0.49, 'ZYX'))
const PALE = new Color('#dfe8da')

export async function creer(surPanne) {
  await document.fonts.load('800 40px "Bricolage Grotesque Variable"', 'MOPRAL')
  const { scene, camera, toile, animer } = creerScene(8.8, surPanne) // la toile dépasse du dessin de 10 % en haut et en bas (style.css)

  const gelule = new Group()
  gelule.scale.setScalar(1.05)
  gelule.quaternion.copy(REPOS)
  scene.add(gelule)

  const corps = new Mesh(coque({ rayon: 1, epaisseur: 0.07, fond: -2, bord: 0.9 }), matiere(ROSE))
  const tete = new Mesh(coque({ rayon: 1.08, epaisseur: 0.07, fond: 1.6, bord: 0.2 }), matiere(BRUN))
  corps.userData.code = 'gelatine'
  tete.userData.code = 'dioxyde_de_titane'

  // Le nom, imprimé sur l'arrondi. Le cylindre est tourné pour que le texte suive l'axe de la gélule.
  const encre = new Mesh(
    new CylinderGeometry(1.006, 1.006, 2.1, 40, 1, true, -0.32, 0.64).rotateZ(-Math.PI / 2),
    matiere('#3a1a10', { transparent: true, side: 0, polygonOffset: true, polygonOffsetFactor: -2, map: nomImprime() }),
  )
  encre.position.x = -0.92
  encre.userData.code = 'soja'
  corps.add(encre)
  gelule.add(corps, tete)

  const visage = new MeshBasicMaterial({ map: sourire(), transparent: true, polygonOffset: true, polygonOffsetFactor: -2 })
  const boule = new SphereGeometry(RAYON_GRAIN, 32, 24)
  const devant = new SphereGeometry(RAYON_GRAIN * 1.01, 20, 16, Math.PI / 2 - 0.8, 1.6, Math.PI / 2 - 0.8, 1.6)
  const blanc = matiere('#ffffff')
  const jaune = matiere('#ffd23a')
  const grains = GRAINS.map(([x, y, z, lactose], rang) => {
    const grain = new Mesh(boule, lactose ? jaune : blanc)
    grain.add(new Mesh(devant, visage))
    grain.userData = {
      code: lactose ? 'lactose' : null,
      dehors: new Vector3(x * 1.15 + 0.72, y * 1.1, z),
      // Fermée, ils se serrent dans la gélule, chacun du côté d'où il sortira.
      dedans: new Vector3(x * 2 - 0.2, y * 0.75, z * 0.75),
      rang, taille: { valeur: 1, vitesse: 0 },
    }
    gelule.add(grain)
    return grain
  })
  const matieres = { gelatine: [corps.material], dioxyde_de_titane: [tete.material], soja: [encre.material], lactose: [jaune], '': [blanc] }

  // Le bout de chaque trait, accroché à sa partie.
  const ancres = {
    soja: accrocher(encre, 0.1, 0.12, 1),
    dioxyde_de_titane: accrocher(tete, 1.5, 0.75, 0.75),
    lactose: grains[8],
    gelatine: accrocher(corps, -2.1, -0.62, 0.78),
  }

  let place
  let couche
  let liens = {}
  let survol = null // partie sous la souris
  let choix = null // étiquette survolée ou atteinte au clavier
  let demandee = null // ouverture voulue par un clic ; sinon, c'est le défilement qui décide
  const ouverture = { valeur: 0.3, vitesse: 0 }

  // --- Souris et doigt -------------------------------------------------------------------------
  const rayon = new Raycaster()
  const pointeur = new Vector2()
  const elan = new Vector2()
  let prise = null
  let repos = 0

  function viser(e) {
    const cadre = toile.getBoundingClientRect()
    pointeur.set((e.clientX - cadre.left) / cadre.width * 2 - 1, 1 - (e.clientY - cadre.top) / cadre.height * 2)
    rayon.setFromCamera(pointeur, camera)
    return rayon.intersectObjects([corps, tete, ...grains], true)[0]?.object
  }
  const codeDe = (objet) => objet?.userData.code ?? objet?.parent?.userData.code ?? null

  function tourner(dx, dy) {
    const pas = new Quaternion().setFromEuler(new Euler(dy, dx, 0))
    gelule.quaternion.premultiply(pas).normalize()
  }

  toile.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return
    prise = { x: e.clientX, y: e.clientY, chemin: 0, tactile: e.pointerType === 'touch' }
    elan.set(0, 0)
    toile.setPointerCapture(e.pointerId)
  })
  toile.addEventListener('pointermove', (e) => {
    if (!prise) {
      const objet = viser(e)
      survol = codeDe(objet)
      toile.style.cursor = objet ? 'pointer' : 'grab'
      return
    }
    const dx = e.clientX - prise.x
    // Au doigt, le geste vertical sert à faire défiler la page.
    const dy = prise.tactile ? 0 : e.clientY - prise.y
    prise.x = e.clientX
    prise.y = e.clientY
    prise.chemin += Math.hypot(dx, dy)
    if (prise.chemin < 6) return
    toile.style.cursor = 'grabbing'
    elan.set(dx * 0.01, dy * 0.01)
    tourner(elan.x, elan.y)
  })
  toile.addEventListener('pointerup', (e) => {
    if (!prise) return
    const touche = prise.chemin < 6 ? viser(e) : null
    prise = null
    repos = 0
    toile.style.cursor = 'grab'
    if (!touche) return
    survol = codeDe(touche)
    basculer()
  })
  toile.addEventListener('pointercancel', () => { prise = null })
  toile.addEventListener('pointerleave', (e) => {
    if (e.pointerType !== 'touch') survol = null
  })

  const ouverte = () => ouverture.valeur + ouverture.vitesse * 0.1 > 0.6
  function basculer() {
    demandee = ouverte() ? 0 : 1.1
    nommerBouton()
  }
  function nommerBouton() {
    const texte = (demandee ?? ouverture.valeur) > 0.6 ? 'Refermer la gélule' : 'Ouvrir la gélule'
    const bouton = couche.querySelector('button')
    if (bouton.textContent !== texte) bouton.textContent = texte
  }

  // --- Affichage ------------------------------------------------------------------------------
  const point = new Vector3()
  const face = new Quaternion()
  const teinte = new Color()

  animer((duree, temps) => {
    const defilement = Number(place.querySelector('.gelule').style.getPropertyValue('--ouverture')) || 1
    const o = ressort(ouverture, demandee ?? defilement, duree)
    const ecart = Math.min(o, 1.2)
    const sortie = Math.max(0, o - 1)
    corps.position.x = -1.1 * ecart
    tete.position.x = 1.4 * ecart
    nommerBouton()

    // Élan après le geste, puis retour doux à la position de départ, où les étiquettes tombent juste.
    if (!prise) {
      repos += duree
      if (elan.length() > 0.0005) {
        tourner(elan.x, elan.y)
        elan.multiplyScalar(Math.exp(-3.5 * duree))
      }
      if (repos > 2.5) gelule.quaternion.slerp(REPOS, 1 - Math.exp(-1.6 * duree))
    }
    gelule.position.y = Math.sin(temps * 1.25) * 0.08

    const actif = choix ?? survol
    face.copy(gelule.quaternion).invert()
    for (const grain of grains) {
      const { dehors, dedans, rang, taille, code } = grain.userData
      const t = Math.min(Math.max(o * 1.25 - 0.2, 0), 1.1)
      grain.position.lerpVectors(dedans, dehors, t)
      grain.position.y += dehors.y * sortie * 0.9 + Math.sin(temps * 1.7 + rang * 1.9) * 0.035 * t
      grain.quaternion.copy(face) // le sourire reste tourné vers nous
      grain.scale.setScalar(ressort(taille, actif === 'lactose' && code ? 1.3 : 1, duree, 160, 12))
    }

    // La partie choisie garde sa couleur, les autres pâlissent.
    const fondu = 1 - Math.exp(-9 * duree)
    for (const [code, liste] of Object.entries(matieres)) {
      for (const m of liste) {
        teinte.copy(m.userData.base)
        if (actif && liens[actif] && actif !== code) teinte.lerp(PALE, code === 'soja' ? 0.5 : 0.72)
        m.color.lerp(teinte, fondu)
      }
    }
    for (const [code, lien] of Object.entries(liens)) {
      lien.a.classList.toggle('active', code === actif)
      ancres[code].getWorldPosition(point).project(camera)
      lien.trait.setAttribute('x2', ((point.x + 1) / 2 * toile.clientWidth).toFixed(1))
      lien.trait.setAttribute('y2', ((1 - point.y) / 2 * toile.clientHeight + toile.offsetTop).toFixed(1))
      // Fermée, on ne voit plus le lactose ni tout le nom : leur trait s'efface.
      const cache = code === 'lactose' || code === 'soja'
      lien.trait.style.opacity = cache ? Math.min(Math.max((o - 0.5) * 3, 0), 1).toFixed(2) : 1
    }
  }, placerTraits)

  function placerTraits() {
    for (const { a, trait } of Object.values(liens)) {
      const enHaut = a.offsetTop < couche.clientHeight / 2
      trait.setAttribute('x1', a.offsetLeft + a.offsetWidth / 2)
      trait.setAttribute('y1', a.offsetTop + (enHaut ? a.offsetHeight : 0))
    }
  }

  return {
    monter(ici, { codes }) {
      place = ici
      choix = null
      survol = null
      couche = document.createElement('div')
      couche.className = 'relief-gelule'
      couche.innerHTML = `
        <svg aria-hidden="true"></svg>
        ${Object.entries(ETIQUETTES).filter(([code]) => codes.has(code)).map(([code, texte]) => `
          <a class="etiquette" href="${lienExcipient(code)}" data-lien data-code="${code}">${texte}</a>`).join('')}
        <p><button type="button" class="pastille"></button><span>Faites-la tourner !</span></p>`
      couche.prepend(toile)
      liens = {}
      couche.querySelectorAll('.etiquette').forEach((a) => {
        const { code } = a.dataset
        const trait = document.createElementNS('http://www.w3.org/2000/svg', 'line')
        couche.querySelector('svg').append(trait)
        liens[code] = { a, trait }
        for (const type of ['pointerenter', 'focus']) a.addEventListener(type, () => { choix = code })
        for (const type of ['pointerleave', 'blur']) a.addEventListener(type, () => { choix = null })
      })
      couche.querySelector('button').addEventListener('click', basculer)
      nommerBouton()
      place.append(couche)
      place.classList.add('en-relief')
      placerTraits()
      document.fonts.ready.then(placerTraits)
    },
    demonter() {
      couche?.remove()
      place?.classList.remove('en-relief')
    },
  }
}

function accrocher(objet, x, y, z) {
  const ancre = new Group()
  ancre.position.set(x, y, z)
  objet.add(ancre)
  return ancre
}

function nomImprime() {
  // Le haut de l'image est du côté ouvert de la gélule : on écrit donc de bas en haut.
  return image(320, 1024, (c) => {
    c.translate(160, 512)
    c.rotate(-Math.PI / 2)
    c.font = '800 236px "Bricolage Grotesque Variable", sans-serif'
    c.textAlign = 'center'
    c.textBaseline = 'middle'
    c.fillStyle = '#fff'
    c.fillText('MOPRAL', 0, 12, 1000)
  })
}

function sourire() {
  return image(256, 256, (c) => {
    c.fillStyle = c.strokeStyle = ENCRE
    c.lineWidth = 17
    c.lineCap = 'round'
    for (const x of [82, 174]) {
      c.beginPath()
      c.arc(x, 104, 19, 0, 7)
      c.fill()
    }
    c.beginPath()
    c.moveTo(82, 158)
    c.quadraticCurveTo(128, 206, 174, 158)
    c.stroke()
  })
}
