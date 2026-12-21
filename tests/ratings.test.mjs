import assert from 'node:assert/strict'
import test from 'node:test'
import { ratingBand, ratingColor, ratingOptions, ratingParts } from '../site-src/ratings.js'

test('rating colors include both endpoints of each band', () => {
  for (const [first, last, color] of [
    [800, 1199, 'gray'], [1200, 1399, 'green'], [1400, 1599, 'cyan'],
    [1600, 1899, 'blue'], [1900, 2099, 'violet'], [2100, 2399, 'orange'],
    [2400, 2599, 'red'], [2600, 2799, 'red'], [2800, 2999, 'red'],
    [3000, 3500, 'legendary'], [3501, 100000, 'black'],
  ]) {
    assert.equal(ratingColor(first), color)
    assert.equal(ratingColor(last), color)
  }
  assert.equal(ratingColor('10000000000000000000000001'), 'black')
  assert.equal(ratingColor(undefined), 'unrated')
})

test('red filters have distinct keys and include only their own 200 points', () => {
  const red = ratingOptions.filter(band => band.color === 'red')
  assert.deepEqual(red.map(band => band.label), ['2400–2599', '2600–2799', '2800–2999'])
  assert.equal(new Set(ratingOptions.map(band => band.min)).size, ratingOptions.length)
  for (const band of red) {
    assert.notEqual(ratingBand(band.min - 1), band)
    assert.equal(ratingBand(band.min), band)
    assert.equal(ratingBand(band.min + 199), band)
    assert.notEqual(ratingBand(band.min + 200), band)
  }
})

test('filter labels agree with the custom upper bands', () => {
  assert.deepEqual(ratingOptions.slice(-3).map(band => band.label), ['3000–3500', '> 3500', '未评级'])
})

test('legendary ratings mark the first digit of each endpoint separately', () => {
  const band = ratingOptions.find(option => option.color === 'legendary')
  assert.deepEqual(ratingParts(band.label, band.color), [
    { first: '3', rest: '000–' }, { first: '3', rest: '500' },
  ])
  assert.deepEqual(ratingParts('3500', ratingColor(3500)), [{ first: '3', rest: '500' }])
  assert.deepEqual(ratingParts('3501', ratingColor(3501)), [{ rest: '3501' }])
})
