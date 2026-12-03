// Converts the value of an <input type="date"> ("YYYY-MM-DD") into the ISO
// timestamp the backend expects.
//
// `new Date('2026-11-30')` is parsed as MIDNIGHT UTC, which in Colombia
// (UTC-5) is 7:00 p. m. of the PREVIOUS day -- every sale/purchase dated
// from the form ended up on the wrong day with a 19:00 time. Instead, the
// picked day is combined with the current LOCAL time of this computer, so
// picking today records "now" and picking another day keeps that day.
export function dateInputToIso(value: string, now: Date = new Date()): string {
  const [year, month, day] = value.split('-').map(Number)

  return new Date(
    year,
    month - 1,
    day,
    now.getHours(),
    now.getMinutes(),
    now.getSeconds(),
  ).toISOString()
}
