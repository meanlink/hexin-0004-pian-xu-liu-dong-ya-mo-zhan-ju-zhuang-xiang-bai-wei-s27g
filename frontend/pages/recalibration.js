import {recalibration, casts} from '../cast-api.js';
import {dimensions, calibrationLabels, offsetLine} from '../fixtures.js';
import {bind} from '../forms.js';
import {can, esc, flash, table, tag} from '../ui.js';

function batchRows(rows) {
  if (!rows.length) return '<p class="empty">卡尺换档发现批量偏差时，先建复测批次，再逐件补录复测读数。</p>';
  return table(
    ['批次', '状态', '复测件数', '覆盖复制件', '四道尺寸中位校正量 (mm)'],
    rows.map(row => [
      row.code,
      {html: tag(calibrationLabels[row.state], row.effective ? 'usable' : 'blocked') +
        (row.effective ? '' : ' <small>满三件才生效，期间暂停比对与封箱</small>')},
      row.sample_size + ' 件',
      row.casts.join('、') || '—',
      offsetLine({offsets: row.offsets})
    ]));
}

function readingFields() {
  return dimensions.map(([key, title]) =>
    '<label>' + title + ' 复测 (mm)<input name="' + key + '" type="number" step=".1" min=".1" required></label>'
  ).join('');
}

export async function recalibrationPage(root) {
  const editable = can('operator', 'admin');
  root.innerHTML = `<div class="page-title"><h2>卡尺复测与整批校正</h2>
    <p>同批至少三件复测后，四道尺寸各取「复测−原读数」的中位数校正全批，净重照旧。校正生效前该批暂停比对和封箱。</p></div>
    <div class="bench"><div><section id="batches" class="work-mat"></section></div>
    ${editable ? `<form id="new-batch" class="form-rail">
      <h3>新建复测批次</h3>
      <label>换档/复测说明<input name="reason" placeholder="卡尺换档后批量复测" required></label>
      <button type="submit">建立批次</button><p data-status hidden role="status"></p>
    </form>
    <form id="new-reading" class="form-rail" hidden>
      <h3>补录复测读数</h3>
      <label>复测批次<select name="batch_code" required></select></label>
      <label>复制件<select name="cast_code" required></select></label>
      <div class="measure-form">${readingFields()}</div>
      <button type="submit">提交复测并重算校正</button><p data-status hidden role="status"></p>
    </form>` : ''}</div>`;

  const target = root.querySelector('#batches');
  const readingForm = root.querySelector('#new-reading');

  async function refresh() {
    const [batches, castRows] = await Promise.all([recalibration.list(), casts.list()]);
    target.innerHTML = batchRows(batches);
    if (editable) {
      // 已生效批次不再受理补录（迟到结果作废，需另开批次），下拉只列待生效批次。
      const openBatches = batches.filter(row => row.state === 'pending');
      const batchSelect = readingForm.querySelector('[name=batch_code]');
      batchSelect.innerHTML = openBatches.map(row =>
        '<option value="' + esc(row.code) + '">' + esc(row.code + ' · ' + row.reason) + '</option>').join('') ||
        '<option value="">没有待生效批次，请先新建</option>';
      readingForm.querySelector('[name=cast_code]').innerHTML = castRows.map(row =>
        '<option value="' + esc(row.code) + '">' + esc(row.code + ' · ' + row.title) + '</option>').join('');
      readingForm.hidden = !openBatches.length;
    }
  }

  await refresh();

  bind(root, '#new-batch', async (body, form) => {
    await recalibration.createBatch(body);
    form.reset();
    await refresh();
    flash(form, '复测批次已建立，补录满三件后校正自动生效');
  });

  bind(root, '#new-reading', async (body, form) => {
    const result = await recalibration.addReading(body.batch_code, body);
    await refresh();
    flash(form, body.batch_code + ' 已重算：' + result.sample_size +
      ' 件复测，状态「' + calibrationLabels[result.state] + '」。' + offsetLine({offsets: result.offsets}));
  });
}
