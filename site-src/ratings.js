// Boundaries are inclusive. The last rated band has no upper limit.
const bands = [
  { min: 800, color: 'gray' },
  { min: 1200, color: 'green' },
  { min: 1400, color: 'cyan' },
  { min: 1600, color: 'blue' },
  { min: 1900, color: 'violet' },
  { min: 2100, color: 'orange' },
  { min: 2400, color: 'red' },
  { min: 2600, color: 'red' },
  { min: 2800, color: 'red' },
  { min: 3000, color: 'legendary' },
  { min: 3501, color: 'black' },
]

// The lower bound identifies a filter even when several bands share a color.
const rated = bands.map(({ min, color }, i) => ({
  min, color,
  label: bands[i + 1] ? min + '–' + (bands[i + 1].min - 1) : '> ' + (min - 1),
}))
const unrated = { min: 0, color: 'unrated', label: '未评级' }
export const ratingOptions = [...rated, unrated]

export function ratingBand(value) {
  return rated.findLast(band => value >= band.min) ?? unrated
}

export function ratingColor(value) {
  return ratingBand(value).color
}

// Both endpoints in the range label have their own leading digit.
export function ratingParts(label, color) {
  if (color !== 'legendary') return [{ rest: label }]
  const scores = label.split('–')
  return scores.map((score, i) => ({
    first: score[0],
    rest: score.slice(1) + (i < scores.length - 1 ? '–' : ''),
  }))
}
