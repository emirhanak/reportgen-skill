// Layout self-check. Runs in the headless browser and leaves its findings in #probe for the builder.
document.fonts.ready.then(() => {
  const problems = [];
  const add = (kind, node, detail) => problems.push({ kind, text: (node.textContent || node.tagName).trim().replace(/\s+/g, ' ').slice(0, 90), detail });
  for (const face of document.fonts) if (face.status === 'error') problems.push({ kind: 'font', text: face.family, detail: 'did not load' });
  document.querySelectorAll('.kpi, .value, td, th, .action > *, .panel, .cols > div, .callout, .cover-top, .cover-bottom, h1, h2, .fig-title').forEach(node => {
    if (node.scrollWidth > node.clientWidth + 1.5 && node.clientWidth > 0) add('overflow', node, `${node.scrollWidth - node.clientWidth}px too wide`);
  });
  document.querySelectorAll('.cover-bottom, .cover').forEach(node => {
    if (node.scrollHeight > node.clientHeight + 1.5) add('overflow', node, `${node.scrollHeight - node.clientHeight}px too tall`);
  });
  const hit = (a, b, slack) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > slack && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > slack;
  const print = document.querySelector('.cover .print'), above = document.querySelector('.cover .sub') || document.querySelector('.cover h1');
  if (print && above && hit(above.getBoundingClientRect(), print.getBoundingClientRect(), 1)) add('collision', above, 'cover title block runs into the cover graphic; shorten the title or subtitle');
  document.querySelectorAll('svg.chart').forEach(svg => {
    const frame = svg.getBoundingClientRect();
    const texts = [...svg.querySelectorAll('text')].map(node => {
      const box = node.getBoundingClientRect(), trim = box.height * 0.2;
      return { node, box: { left: box.left, right: box.right, top: box.top + trim, bottom: box.bottom - trim } };
    });
    texts.forEach(({ node, box }, index) => {
      if (box.left < frame.left - 1.5 || box.right > frame.right + 1.5 || box.bottom > frame.bottom + 1.5) add('overflow', node, 'chart label leaves the chart: ' + svg.getAttribute('aria-label'));
      for (const other of texts.slice(index + 1)) if (hit(box, other.box, 1)) add('collision', node, `overlaps "${other.node.textContent}" in: ${svg.getAttribute('aria-label')}`);
    });
  });
  document.querySelectorAll('table').forEach(table => {
    const edges = {};
    table.querySelectorAll('tbody tr').forEach(row => [...row.cells].forEach((cell, index) => {
      if (!cell.classList.contains('num')) return;
      const right = Math.round(cell.getBoundingClientRect().right);
      if ((edges[index] ??= right) !== right) add('alignment', cell, 'number column is not aligned');
    }));
  });
  const out = document.createElement('pre');
  out.id = 'probe'; out.hidden = true; out.textContent = JSON.stringify(problems);
  document.body.append(out);
});
