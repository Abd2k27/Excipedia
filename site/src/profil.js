// « Mes excipients à éviter » : la liste reste dans le navigateur, rien n'est envoyé.
const CLE = 'excipedia.a-eviter'

let evites = lire()
const abonnes = new Set()

function lire() {
  try {
    const codes = JSON.parse(localStorage.getItem(CLE))
    return new Set(Array.isArray(codes) ? codes.filter((code) => typeof code === 'string') : [])
  } catch {
    return new Set()
  }
}

function changer(nouveaux) {
  evites = nouveaux
  try {
    localStorage.setItem(CLE, JSON.stringify([...evites]))
  } catch {
    // Stockage refusé (navigation privée…) : la liste vaut pour cette visite.
  }
  abonnes.forEach((prevenir) => prevenir())
}

export const profil = {
  get codes() {
    return evites
  },
  // Oublie les catégories qui n'existent plus dans les données.
  limiter(codes) {
    evites = new Set([...evites].filter((code) => codes.includes(code)))
  },
  basculer(code) {
    const nouveaux = new Set(evites)
    if (!nouveaux.delete(code)) nouveaux.add(code)
    changer(nouveaux)
  },
  vider() {
    changer(new Set())
  },
  surChangement(prevenir) {
    abonnes.add(prevenir)
  },
}

// La liste changée dans un autre onglet arrive ici.
window.addEventListener('storage', (evenement) => {
  if (evenement.key !== CLE) return
  evites = lire()
  abonnes.forEach((prevenir) => prevenir())
})
