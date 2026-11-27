import {esc, tag} from './ui.js';

export const dimensions = Object.freeze([
  ['span_mm','弓宽'], ['depth_mm','弓深'], ['crown_mm','冠高'], ['heel_mm','跟高']
]);
export const jawLabels = Object.freeze({L: '左弓', R: '右弓'});
export const sealLabels = Object.freeze({staged: '待封箱', sealed: '已封箱', released: '已拆箱'});
export const calibrationLabels = Object.freeze({pending: '待生效', effective: '已生效'});

export function offsetLine(calibration) {
  if (!calibration) return '';
  const parts = dimensions.map(([key, title]) => {
    const value = calibration.offsets[key];
    const sign = value > 0 ? '+' : '';
    return title + ' ' + sign + value;
  });
  return '校正 ' + parts.join(' / ');
}

export function calibrationTag(calibration) {
  if (!calibration) return '';
  if (!calibration.effective || calibration.state === 'pending') {
    return tag('复测校正待生效', 'blocked');
  }
  return tag('已按 ' + calibration.batch + ' 校正', 'usable');
}

export function measures(row) {
  return '<dl class="measures">' + dimensions.map(([key, title]) =>
    '<div><dt>' + title + '</dt><dd>' + esc(row[key]) + '<small> mm</small></dd></div>'
  ).join('') + '</dl>';
}

export function jawLabel(jaw) {
  return tag(jawLabels[jaw], jaw === 'L' ? 'left-jaw' : 'right-jaw');
}

export function jawOptions() {
  return Object.entries(jawLabels).map(([key,label]) =>
    '<option value="' + key + '">' + label + '</option>').join('');
}

export function measuredFields(weightCaption) {
  return dimensions.map(([key, title]) =>
    '<label>' + title + ' (mm)<input name="' + key + '" type="number" step=".1" min=".1" required></label>'
  ).join('') + '<label>' + weightCaption + ' (g)<input name="mass_g" type="number" min="1" max="1000" step=".1" required></label>';
}

export function fillOptions(rows, label, selected) {
  return rows.map(row => '<option value="' + esc(row.code) + '"' + (row.code === selected ? ' selected' : '') +
      '>' + esc(label(row)) + '</option>').join('');
}
