// Images TMDB en plusieurs tailles : le navigateur prend celle qui suffit à l'écran (largeur et densité de pixels),
// au lieu d'une seule image agrandie (floue sur un grand écran) ou trop lourde (téléphone).

const TMDB = /^(https:\/\/image\.tmdb\.org\/t\/p\/)(w\d+|original)(\/.+)$/
const BACKDROP_SIZES = [['w780', 780], ['w1280', 1280], ['original', 2560]] // « original » : 1920 à 3840 selon l'image
const POSTER_SIZES = [['w500', 500], ['w780', 780], ['original', 1400]]

/** srcset d'une image TMDB ; undefined pour une autre adresse (Plex, relais…). poster : tailles des affiches. */
export function tmdbSrcSet(url, { poster = false } = {}) {
  const m = TMDB.exec(url || '')
  if (!m) return undefined
  return (poster ? POSTER_SIZES : BACKDROP_SIZES).map(([size, w]) => `${m[1]}${size}${m[3]} ${w}w`).join(', ')
}
