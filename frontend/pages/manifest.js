import {casts} from '../cast-api.js';
import {sealLabels, dimensions} from '../fixtures.js';
import {can, esc, flash, tag} from '../ui.js';

function revalidation(row) {
  if (!row.check) return '';
  const blocked = row.check.blockers.length > 0;
  const dims = row.check.dimension_blocks.map(item =>
    `<li><strong>${esc(item.label)}</strong>：净空 ${esc(item.clearance)} mm，要求 ≥ ${esc(item.allowance)} mm</li>`
  ).join('');
  const clearanceLine = dimensions.map(([key, title]) =>
    title + ' ' + row.check.clearances[key]).join(' · ');
  return `<div class="recheck ${blocked ? 'is-blocked' : 'is-ok'}">
    <div class="recheck-head">${blocked ? tag('新读数重验未过', 'blocked') : tag('新读数重验通过', 'usable')}
      <small>各切面净空：${esc(clearanceLine)} mm</small></div>
    ${blocked ? `<ul class="dim-blocks">${dims}</ul>
      <p class="hint">余量不足仍占原槽，请到「形态比对」换到合适托槽后才可封箱。</p>` : ''}
    ${row.calibration ? `<small>当前按复测批次 ${esc(row.calibration.batch)} 的校正读数核对。</small>` : ''}
  </div>`;
}

function slips(rows) {
  if (!rows.length) return '<p class="empty">完成一次托槽装填后，这里会出现可封箱的装填签。</p>';
  return rows.map(row => {
    const action = {staged: ['close', '核对并封签'], sealed: ['unpack', '确认拆箱']}[row.state];
    const blocked = row.state === 'staged' && row.check && row.check.blockers.length > 0;
    return `<article class="seal-slip">
      <div class="slip-top"><span>${esc(row.code)}</span>${tag(sealLabels[row.state], row.state)}</div>
      <h3>${esc(row.title)}</h3>
      <dl><div><dt>目的地</dt><dd>${esc(row.site)}</dd></div>
      <div><dt>${row.state === 'released' ? '上次箱位' : '当前装填'}</dt>
      <dd>${esc(row.slot_code ? row.chest + ' / ' + row.slot_code : row.previous_slot)}</dd></div></dl>
      ${revalidation(row)}
      ${can('admin') && action ? '<button type="button" data-seal="' + esc(row.code) + '" data-action="' + action[0] + '"' +
        (blocked ? ' disabled title="新读数下余量不足，需先换槽"' : '') + '>' +
        (blocked ? '余量卡住，待换槽' : action[1]) + '</button>' : ''}
    </article>`;
  }).join('');
}

export async function manifest(root) {
  root.innerHTML = `<div class="page-title"><h2>封签与接箱单</h2><p>运送前封签，巡讲收场后确认拆箱，空槽回到托槽切面。复测校正生效时会用新读数重验待封签。</p></div>
    <p data-status hidden role="status"></p><section class="seal-bundle" aria-label="封签"></section>`;
  const bundle = root.querySelector('.seal-bundle');
  bundle.innerHTML = slips(await casts.manifest());
  bundle.addEventListener('click', async event => {
    const button = event.target.closest('[data-action]');
    if (!button || button.disabled) return;
    button.disabled = true;
    try {
      const row = await casts.changeSeal(button.dataset.seal, button.dataset.action);
      bundle.innerHTML = slips(await casts.manifest());
      flash(root, row.code + ' · ' + sealLabels[row.state]);
    } catch (error) {
      flash(root, error.message, 'error');
      bundle.innerHTML = slips(await casts.manifest());
    }
  });
}
