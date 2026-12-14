/** Números de página: primeira, última e uma janela de 5 ao redor da atual (null = reticências). */
export function pageButtons(current: number, last: number): (number | null)[] {
  const wanted = new Set<number>([1, last]);
  for (let p = current - 2; p <= current + 2; p++) wanted.add(p);
  if (current <= 4) for (let p = 1; p <= 6; p++) wanted.add(p);
  if (current >= last - 3) for (let p = last - 5; p <= last; p++) wanted.add(p);
  const pages = [...wanted].filter((p) => p >= 1 && p <= last).sort((a, b) => a - b);
  const out: (number | null)[] = [];
  pages.forEach((p, i) => {
    if (i > 0 && p - pages[i - 1] > 1) out.push(null);
    out.push(p);
  });
  return out;
}
