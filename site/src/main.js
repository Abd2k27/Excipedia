import './style.css'
import * as duckdb from '@duckdb/duckdb-wasm'
import { initDuckDB } from './db/duckdb.js'

async function main() {
  const app = document.querySelector('#app')

  app.innerHTML = `
    <main class="container">
      <h1>Excipedia</h1>
      <p>Chargement des données...</p>
    </main>
  `

  try {
    const { db, conn } = await initDuckDB()

    // Dossier des données, relatif à l'adresse de publication (/Excipedia/ sur GitHub Pages).
    // Adresse complète : DuckDB-WASM charge les fichiers depuis un worker.
    const donnees = new URL(import.meta.env.BASE_URL + 'donnees/', location.href).href

    const files = [
      'medicaments.parquet',
      'presences.parquet',
      'excipients.parquet',
      'membres.parquet',
      'groupes.parquet',
      'categories.parquet'
    ]

    for (const file of files) {
      await db.registerFileURL(
        file,
        donnees + file,
        duckdb.DuckDBDataProtocol.HTTP,
        false
      )
    }

    await conn.query(`
      CREATE VIEW medicaments AS
      SELECT * FROM read_parquet('medicaments.parquet');

      CREATE VIEW presences AS
      SELECT * FROM read_parquet('presences.parquet');

      CREATE VIEW excipients AS
      SELECT * FROM read_parquet('excipients.parquet');

      CREATE VIEW membres AS
      SELECT * FROM read_parquet('membres.parquet');

      CREATE VIEW groupes AS
      SELECT * FROM read_parquet('groupes.parquet');

      CREATE VIEW categories AS
      SELECT * FROM read_parquet('categories.parquet');
    `)

    const result = await conn.query(`
      SELECT cis, denomination, titulaire
      FROM medicaments
      ORDER BY denomination
    `)

    const medicines = result.toArray()

    const categoryResult = await conn.query(`
      SELECT code, libelle, note, ordre
      FROM categories
      ORDER BY ordre
    `)

    const categoryDefinitions = categoryResult.toArray()

    const categoryLabels = Object.fromEntries(
      categoryDefinitions.map(category => [
        category.code,
        category.libelle
      ])
    )

    const presenceLabels = {
      directe: 'Présence dans la composition',
      melange: 'Présent dans un mélange',
      trace: 'Trace possible',
      ansm_seulement: 'Signalé par l’ANSM'
    }

    const availabilityLabels = {
      DISPONIBLE: 'Disponible',
      PARTIELLE: 'Disponibilité partielle',
      INDISPONIBLE: 'Indisponible'
    }

    const sourceLabels = {
      ansm: 'ANSM',
      ema: 'EMA',
      incomplete: 'Composition incomplète',
      incomplete_inconnue: 'Composition incomplète'
    }

    const metaResponse = await fetch(donnees + 'meta.json')
    const meta = await metaResponse.json()

    function normalizeText(text = '') {
      return text
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .trim()
    }

    function updateUrl(params = {}) {
      const url = new URL(window.location.href)

      url.search = ''

      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '') {
          url.searchParams.set(key, value)
        }
      })

      window.history.pushState({}, '', url)
    }

    function getLayout(content) {
      return `
        <main class="container">

          <div class="topbar">
            <button id="brand-home" class="brand-button">
              Excipedia
            </button>

            <nav class="main-nav">
              <button id="nav-home">Accueil</button>
              <button id="nav-about">À propos</button>
            </nav>
          </div>

          ${content}

          <footer class="footer">
            <div>
              <strong>Excipedia</strong>

              <p>
                Comparateur ouvert des excipients des médicaments
                génériques en France.
              </p>
            </div>

            <div class="footer-meta">
              <span>
                Données ANSM :
                ${meta.date_jeu_ansm ?? 'date non disponible'}
              </span>

              <span>
                Sources : ANSM et EMA
              </span>
            </div>

            <p class="footer-warning">
              Excipedia informe ; il ne remplace ni le RCP officiel
              ni l'avis d'un pharmacien ou d'un médecin.
            </p>
          </footer>

        </main>
      `
    }

    function attachNavigation() {
      const homeButtons = [
        document.querySelector('#nav-home'),
        document.querySelector('#brand-home')
      ]

      homeButtons.forEach(button => {
        if (button) {
          button.addEventListener('click', () => {
            updateUrl()
            showSearch(false)
          })
        }
      })

      const aboutButton = document.querySelector('#nav-about')

      if (aboutButton) {
        aboutButton.addEventListener('click', () => {
          updateUrl({ about: '1' })
          showAbout(false)
        })
      }
    }

    function showSearch(updateHistory = true) {
      if (updateHistory) {
        updateUrl()
      }

      document.title = 'Excipedia — Comparateur d’excipients'

      app.innerHTML = getLayout(`
        <header class="hero-header">

          <span class="eyebrow">
            Données officielles françaises
          </span>

          <h1>
            Comparez les excipients simplement
          </h1>

          <p>
            Recherchez un médicament, consultez sa composition
            et comparez les alternatives de son groupe générique.
          </p>

          <small class="data-date">
            Données ANSM du ${meta.date_jeu_ansm ?? '—'}
          </small>

        </header>

        <section class="search-section">

          <label for="search">
            Rechercher un médicament ou un laboratoire
          </label>

          <input
            id="search"
            type="text"
            placeholder="Ex. Oméprazole 20 mg, Biogaran..."
            autocomplete="off"
          />

          <p class="search-help">
            La recherche ignore les accents et la casse.
          </p>

          <div id="results"></div>

        </section>

        <section class="home-info-grid">

          <article class="home-info-card">
            <span class="home-info-icon">1</span>
            <h2>Recherchez</h2>
            <p>Sélectionnez le médicament que vous utilisez.</p>
          </article>

          <article class="home-info-card">
            <span class="home-info-icon">2</span>
            <h2>Vérifiez</h2>
            <p>
              Consultez les excipients identifiés dans le RCP officiel.
            </p>
          </article>

          <article class="home-info-card">
            <span class="home-info-icon">3</span>
            <h2>Comparez</h2>
            <p>
              Filtrez les médicaments équivalents selon les excipients à éviter.
            </p>
          </article>

        </section>

        <p class="warning">
          « Non identifié » signifie que l'excipient n'a pas été retrouvé
          dans la composition officielle disponible.
          Cela ne signifie pas « garanti sans ».
        </p>
      `)

      attachNavigation()

      const searchInput = document.querySelector('#search')
      const resultsContainer = document.querySelector('#results')

      searchInput.focus()

      searchInput.addEventListener('input', event => {
        displayResults(event.target.value)
      })

      function displayResults(searchTerm) {
        resultsContainer.innerHTML = ''

        const normalizedSearch = normalizeText(searchTerm)

        if (normalizedSearch.length < 2) {
          return
        }

        const words = normalizedSearch
          .split(/\s+/)
          .filter(Boolean)

        const filtered = medicines
          .filter(medicine => {
            const searchable = normalizeText(
              `${medicine.denomination} ${medicine.titulaire ?? ''}`
            )

            return words.every(word =>
              searchable.includes(word)
            )
          })
          .slice(0, 12)

        if (filtered.length === 0) {
          resultsContainer.innerHTML = `
            <div class="no-result">
              <strong>Aucun résultat</strong>
              <span>
                Essayez un autre nom de médicament ou de laboratoire.
              </span>
            </div>
          `
          return
        }

        filtered.forEach(medicine => {
          const card = document.createElement('button')

          card.className = 'medicine-result'

          card.innerHTML = `
            <div>
              <strong>${medicine.denomination}</strong>
              <span>${medicine.titulaire ?? ''}</span>
            </div>

            <span class="result-arrow">→</span>
          `

          card.addEventListener('click', () => {
            updateUrl({ med: medicine.cis })
            showMedicine(medicine.cis, false)
          })

          resultsContainer.appendChild(card)
        })
      }
    }

    function showAbout(updateHistory = true) {
      if (updateHistory) {
        updateUrl({ about: '1' })
      }

      document.title = 'À propos — Excipedia'

      app.innerHTML = getLayout(`
        <section class="about-page">

          <header class="page-header">
            <span class="eyebrow">À propos</span>

            <h1>
              Comment fonctionne Excipedia ?
            </h1>

            <p>
              Excipedia transforme des données pharmaceutiques officielles
              en informations plus faciles à consulter et à comparer.
            </p>
          </header>

          <section class="info-card">
            <h2>Le principe</h2>

            <p>
              Deux médicaments appartenant à un même groupe générique
              contiennent la même substance active, mais leurs excipients
              peuvent différer.
            </p>

            <p>
              Excipedia permet de visualiser ces différences
              et de comparer les médicaments d'un même groupe.
            </p>
          </section>

          <section class="about-grid">

            <article class="info-card">
              <h2>Source ANSM</h2>

              <p>
                La majorité des données provient du jeu ANSM Open Data.
              </p>
            </article>

            <article class="info-card">
              <h2>Source EMA</h2>

              <p>
                Pour certains médicaments autorisés au niveau européen,
                Excipedia utilise les RCP français publiés par l'EMA.
              </p>
            </article>

          </section>

          <section class="info-card">
            <h2>Comment les excipients sont-ils trouvés ?</h2>

            <ol class="process-list">
              <li>Le RCP officiel du médicament est récupéré.</li>
              <li>La section 6.1 « Liste des excipients » est lue.</li>
              <li>Les excipients sont extraits et structurés.</li>
              <li>
                Ils sont rattachés aux catégories suivies par Excipedia.
              </li>
              <li>
                Les médicaments d'un même groupe générique sont comparés.
              </li>
            </ol>
          </section>

          <section class="info-card">
            <h2>Que signifie « non identifié » ?</h2>

            <p>
              Cela signifie que l'excipient n'a pas été retrouvé
              dans les informations officielles analysées.
            </p>

            <p>
              Cela ne constitue jamais une garantie d'absence.
              En cas d'allergie, d'intolérance ou de doute,
              le RCP officiel et l'avis d'un professionnel de santé
              restent les références.
            </p>
          </section>

          <section class="info-card">
            <h2>Fraîcheur des données</h2>

            <p>
              Jeu ANSM utilisé :
              <strong>${meta.date_jeu_ansm ?? 'date non disponible'}</strong>
            </p>
          </section>

        </section>
      `)

      attachNavigation()
    }

    async function showMedicine(cis, updateHistory = true) {
      if (updateHistory) {
        updateUrl({ med: cis })
      }

      const medResult = await conn.query(`
        SELECT *
        FROM medicaments
        WHERE cis = '${cis}'
        LIMIT 1
      `)

      const medicine = medResult.toArray()[0]

      if (!medicine) {
        showNotFound()
        return
      }

      document.title = `${medicine.denomination} — Excipedia`

      const presenceResult = await conn.query(`
        SELECT categorie, presence, preuve, libelles
        FROM presences
        WHERE cis = '${cis}'
        ORDER BY categorie
      `)

      const presences = presenceResult.toArray()

      const excipientResult = await conn.query(`
        SELECT partie, libelle, numero_e, contenu_dans, trace
        FROM excipients
        WHERE cis = '${cis}'
        ORDER BY ordre
        LIMIT 40
      `)

      const excipients = excipientResult.toArray()

      const groupResult = await conn.query(`
        SELECT
          g.code_groupe,
          g.libelle,
          m.role
        FROM membres m
        JOIN groupes g
          ON g.code_groupe = m.code_groupe
        WHERE m.cis = '${cis}'
      `)

      const groups = groupResult.toArray()

      app.innerHTML = getLayout(`

        <button id="back" class="back-button">
          ← Retour à la recherche
        </button>

        <section class="medicine-header">
          <h1>${medicine.denomination}</h1>
          <p>${medicine.titulaire ?? ''}</p>
        </section>

        <div class="medicine-summary">

          <span class="summary-pill">
            ${availabilityLabels[medicine.disponibilite] ?? 'Disponibilité inconnue'}
          </span>

          <span class="summary-pill">
            ${sourceLabels[medicine.source_composition] ?? 'Source inconnue'}
          </span>

          ${
            medicine.libelle_atc
              ? `
                <span class="summary-pill">
                  ${medicine.libelle_atc}
                </span>
              `
              : ''
          }

        </div>

        <section class="info-card">
          <h2>Excipients sensibles identifiés</h2>

          ${
            presences.length === 0
              ? `
                <p>
                  Aucune des catégories suivies par Excipedia
                  n'a été identifiée dans les données disponibles.
                </p>
              `
              : presences.map(item => `
                  <div class="presence-item">

                    <strong>
                      ${categoryLabels[item.categorie] ?? item.categorie}
                    </strong>

                    <span>
                      ${presenceLabels[item.presence] ?? item.presence}
                    </span>

                    ${
                      item.libelles
                        ? `<small>${item.libelles}</small>`
                        : ''
                    }

                  </div>
                `).join('')
          }
        </section>

        ${
          groups.length > 0
            ? `
              <section class="compare-cta">

                <div>
                  <span class="eyebrow">Groupe générique</span>

                  <h2>
                    Comparez les médicaments équivalents
                  </h2>

                  <p>
                    Choisissez les excipients que vous souhaitez éviter
                    et voyez quelles alternatives correspondent.
                  </p>
                </div>

                <button
                  id="compare"
                  class="primary-button"
                >
                  Comparer les équivalents
                </button>

              </section>
            `
            : ''
        }

        <section class="info-card">
          <h2>Composition complète</h2>

          ${
            excipients.length === 0
              ? '<p>Composition non disponible.</p>'
              : excipients.map(item => `
                  <div class="excipient-item">

                    ${
                      item.partie
                        ? `<small>${item.partie}</small>`
                        : ''
                    }

                    <strong>${item.libelle}</strong>

                    ${
                      item.numero_e
                        ? `<span>${item.numero_e}</span>`
                        : ''
                    }

                  </div>
                `).join('')
          }

          ${
            medicine.url_rcp
              ? `
                <a
                  class="rcp-link"
                  href="${medicine.url_rcp}"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Consulter le RCP officiel ↗
                </a>
              `
              : ''
          }

        </section>

        <p class="warning">
          Excipedia restitue les informations trouvées dans les sources
          officielles disponibles. Il ne garantit pas l'absence absolue
          d'un excipient.
        </p>
      `)

      attachNavigation()

      document.querySelector('#back')
        .addEventListener('click', () => {
          updateUrl()
          showSearch(false)
        })

      const compareButton = document.querySelector('#compare')

      if (compareButton) {
        compareButton.addEventListener('click', () => {
          updateUrl({
            med: cis,
            compare: groups[0].code_groupe
          })

          showComparison(
            groups[0].code_groupe,
            cis,
            false
          )
        })
      }
    }

    async function showComparison(
      codeGroupe,
      selectedCis,
      updateHistory = true
    ) {
      if (updateHistory) {
        updateUrl({
          med: selectedCis,
          compare: codeGroupe
        })
      }

      const groupResult = await conn.query(`
        SELECT *
        FROM groupes
        WHERE code_groupe = '${codeGroupe}'
        LIMIT 1
      `)

      const group = groupResult.toArray()[0]

      if (!group) {
        showNotFound()
        return
      }

      document.title = `Comparer les équivalents — Excipedia`

      const memberResult = await conn.query(`
        SELECT
          med.cis,
          med.denomination,
          med.titulaire,
          med.disponibilite,
          med.source_composition,
          mb.role
        FROM membres mb
        JOIN medicaments med
          ON med.cis = mb.cis
        WHERE mb.code_groupe = '${codeGroupe}'
        ORDER BY med.denomination
      `)

      const members = memberResult.toArray()

      const presenceResult = await conn.query(`
        SELECT
          p.cis,
          p.categorie,
          p.presence
        FROM presences p
        JOIN membres mb
          ON mb.cis = p.cis
        WHERE mb.code_groupe = '${codeGroupe}'
      `)

      const allPresences = presenceResult.toArray()

      app.innerHTML = getLayout(`

        <button id="back-med" class="back-button">
          ← Retour au médicament
        </button>

        <header class="page-header">

          <span class="eyebrow">
            Comparaison
          </span>

          <h1>
            Choisissez les excipients à éviter
          </h1>

          <p>
            Excipedia compare uniquement les médicaments
            appartenant au même groupe générique officiel.
          </p>

        </header>

        <section class="info-card">

          <h2>Excipients à éviter</h2>

          <div class="filters">

            ${categoryDefinitions.map(category => `
              <label
                class="filter-option"
                title="${category.note ?? ''}"
              >

                <input
                  type="checkbox"
                  value="${category.code}"
                  class="category-filter"
                >

                <span>${category.libelle}</span>

              </label>
            `).join('')}

          </div>

          <div class="availability-filter">

            <label>

              <input
                id="available-only"
                type="checkbox"
                checked
              >

              Afficher uniquement les médicaments disponibles

            </label>

          </div>

        </section>

        <section>

          <div class="results-heading">
            <div>
              <span class="eyebrow">Résultats</span>
              <h2 id="result-count"></h2>
            </div>

            <span class="group-count">
              ${members.length} médicament(s) dans le groupe
            </span>
          </div>

          <div id="comparison-results"></div>

        </section>

        <p class="warning">
          Les filtres considèrent comme présence les mentions directes,
          les mélanges, les traces et les signalements ANSM.
        </p>
      `)

      attachNavigation()

      document.querySelector('#back-med')
        .addEventListener('click', () => {
          updateUrl({ med: selectedCis })
          showMedicine(selectedCis, false)
        })

      const filters = document.querySelectorAll('.category-filter')
      const availableOnly =
        document.querySelector('#available-only')

      filters.forEach(filter => {
        filter.addEventListener('change', updateComparison)
      })

      availableOnly.addEventListener(
        'change',
        updateComparison
      )

      updateComparison()

      function updateComparison() {
        const selectedCategories = Array.from(filters)
          .filter(filter => filter.checked)
          .map(filter => filter.value)

        const resultsContainer =
          document.querySelector('#comparison-results')

        const count =
          document.querySelector('#result-count')

        const compatible = []
        const excluded = []

        const onlyAvailable =
          availableOnly.checked

        members.forEach(member => {
          const memberPresences = allPresences
            .filter(p => p.cis === member.cis)
            .map(p => p.categorie)

          const compositionKnown =
            member.source_composition === 'ansm' ||
            member.source_composition === 'ema'

          let matches = true

          if (
            onlyAvailable &&
            member.disponibilite === 'INDISPONIBLE'
          ) {
            matches = false
          }

          if (
            !compositionKnown &&
            selectedCategories.length > 0
          ) {
            matches = false
          }

          for (const category of selectedCategories) {
            if (memberPresences.includes(category)) {
              matches = false
            }
          }

          const enriched = {
            ...member,
            categories: memberPresences,
            compositionKnown
          }

          if (matches) {
            compatible.push(enriched)
          } else {
            excluded.push(enriched)
          }
        })

        const availabilityOrder = {
          DISPONIBLE: 0,
          PARTIELLE: 1,
          INDISPONIBLE: 2
        }

        compatible.sort((a, b) => {
          return (
            (availabilityOrder[a.disponibilite] ?? 9) -
            (availabilityOrder[b.disponibilite] ?? 9)
          )
        })

        excluded.sort((a, b) => {
          return (
            (availabilityOrder[a.disponibilite] ?? 9) -
            (availabilityOrder[b.disponibilite] ?? 9)
          )
        })

        count.textContent =
          selectedCategories.length === 0
            ? `${compatible.length} médicament(s) affiché(s)`
            : `${compatible.length} médicament(s) correspondent`

        resultsContainer.innerHTML = `
          <div class="comparison-list">

            ${compatible.map(member =>
              renderMedicineCard(
                member,
                true,
                selectedCategories,
                member.cis === selectedCis
              )
            ).join('')}

            ${
              excluded.length > 0
                ? `
                  <h3 class="excluded-title">
                    Ne correspondent pas aux critères
                  </h3>

                  ${excluded.map(member =>
                    renderMedicineCard(
                      member,
                      false,
                      selectedCategories,
                      member.cis === selectedCis
                    )
                  ).join('')}
                `
                : ''
            }

          </div>
        `

        document.querySelectorAll('.comparison-card')
          .forEach(card => {

            card.addEventListener('click', () => {
              const cis = card.dataset.cis

              updateUrl({ med: cis })
              showMedicine(cis, false)
            })

            card.addEventListener(
              'keydown',
              event => {
                if (
                  event.key === 'Enter' ||
                  event.key === ' '
                ) {
                  event.preventDefault()

                  const cis = card.dataset.cis

                  updateUrl({ med: cis })
                  showMedicine(cis, false)
                }
              }
            )

          })
      }
    }

    function renderMedicineCard(
      member,
      compatible,
      selectedCategories,
      isCurrent
    ) {
      let status = ''

      if (!member.compositionKnown) {
        status = `
          <span class="unknown">
            ? Composition incomplète
          </span>
        `
      } else if (compatible) {
        status = `
          <span class="compatible">
            ✓ Correspond aux critères
          </span>
        `
      } else {
        status = `
          <span class="excluded">
            ⚠ Ne correspond pas aux critères
          </span>
        `
      }

      const selectedDetails = selectedCategories
        .map(category => {
          const label =
            categoryLabels[category] ?? category

          if (!member.compositionKnown) {
            return `
              <span class="category-status unknown">
                ? ${label}
              </span>
            `
          }

          if (member.categories.includes(category)) {
            return `
              <span class="category-status contains">
                ⚠ ${label}
              </span>
            `
          }

          return `
            <span class="category-status clear">
              ✓ ${label} non identifié
            </span>
          `
        })
        .join('')

      const availabilityClass =
        member.disponibilite === 'DISPONIBLE'
          ? 'availability available'
          : member.disponibilite === 'PARTIELLE'
            ? 'availability partial'
            : 'availability unavailable'

      return `
        <article
          class="comparison-card ${isCurrent ? 'current-medicine' : ''}"
          data-cis="${member.cis}"
          tabindex="0"
          role="button"
        >

          <div class="comparison-card-header">

            <div>

              <strong>
                ${member.denomination}
              </strong>

              <p>
                ${member.titulaire ?? ''}
              </p>

            </div>

            <span class="card-arrow">
              →
            </span>

          </div>

          ${
            isCurrent
              ? `
                <span class="current-label">
                  Médicament consulté
                </span>
              `
              : ''
          }

          ${status}

          ${
            selectedCategories.length > 0
              ? `
                <div class="category-details">
                  ${selectedDetails}
                </div>
              `
              : ''
          }

          <span class="${availabilityClass}">
            ${availabilityLabels[member.disponibilite] ?? 'Disponibilité non renseignée'}
          </span>

        </article>
      `
    }

    function showNotFound() {
      document.title = 'Page introuvable — Excipedia'

      app.innerHTML = getLayout(`
        <section class="info-card">
          <h1>Contenu introuvable</h1>

          <p>
            Le médicament ou le groupe demandé n'existe pas
            dans les données actuellement chargées.
          </p>

          <button id="notfound-home" class="primary-button">
            Retour à l'accueil
          </button>
        </section>
      `)

      attachNavigation()

      document.querySelector('#notfound-home')
        .addEventListener('click', () => {
          updateUrl()
          showSearch(false)
        })
    }

    async function routeFromUrl() {
      const params = new URLSearchParams(
        window.location.search
      )

      const about = params.get('about')
      const med = params.get('med')
      const compare = params.get('compare')

      if (about === '1') {
        showAbout(false)
        return
      }

      if (med && compare) {
        await showComparison(compare, med, false)
        return
      }

      if (med) {
        await showMedicine(med, false)
        return
      }

      showSearch(false)
    }

    window.addEventListener('popstate', () => {
      routeFromUrl()
    })

    await routeFromUrl()

  } catch (error) {
    console.error(error)

    app.innerHTML = `
      <main class="container">
        <h1>Excipedia</h1>
        <p>Erreur lors du chargement des données.</p>
        <pre>${error.message}</pre>
      </main>
    `
  }
}

main()
