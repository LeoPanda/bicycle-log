/**
 * DOM-safe Leaflet popup builders.
 * Uses only document.createElement and textContent to prevent XSS.
 */

function createContainer(minWidthPx: number): HTMLDivElement {
  const root = document.createElement('div');
  root.style.fontSize = '12px';
  root.style.minWidth = `${minWidthPx}px`;
  root.style.lineHeight = '1.45';
  return root;
}

function createBadge(text: string, color: string): HTMLDivElement {
  const badge = document.createElement('div');
  badge.textContent = text;
  badge.style.color = color;
  badge.style.fontWeight = '700';
  badge.style.fontSize = '10px';
  badge.style.marginBottom = '2px';
  return badge;
}

function createTitle(text: string): HTMLDivElement {
  const title = document.createElement('div');
  title.textContent = text;
  title.style.color = '#0f172a';
  title.style.fontWeight = '700';
  title.style.fontSize = '13px';
  title.style.marginBottom = '2px';
  return title;
}

function createSubText(text: string, color = '#475569', fontSize = '12px'): HTMLDivElement {
  const el = document.createElement('div');
  el.textContent = text;
  el.style.color = color;
  el.style.fontSize = fontSize;
  return el;
}

function createActionButton(label: string, bgColor: string, onClick: () => void): HTMLButtonElement {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = label;
  btn.style.marginTop = '8px';
  btn.style.width = '100%';
  btn.style.padding = '6px 10px';
  btn.style.backgroundColor = bgColor;
  btn.style.color = '#ffffff';
  btn.style.border = 'none';
  btn.style.borderRadius = '6px';
  btn.style.fontSize = '11px';
  btn.style.fontWeight = '700';
  btn.style.cursor = 'pointer';
  btn.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    onClick();
  });
  return btn;
}

export function createActivityPopup(params: {
  name: string;
  distanceKm?: number;
  onDetailClick: () => void;
}): HTMLElement {
  const root = createContainer(164);
  root.appendChild(createTitle(params.name));
  root.appendChild(createSubText(`距離: ${params.distanceKm ?? 0} km`));
  root.appendChild(createActionButton('ルート詳細を見る ➔', '#2563eb', params.onDetailClick));
  return root;
}

export function createRoutePopup(params: {
  name: string;
  activityCount: number;
  onDetailClick: () => void;
}): HTMLElement {
  const root = createContainer(172);
  root.appendChild(createBadge('定番ルート', '#047857'));
  root.appendChild(createTitle(params.name));
  root.appendChild(createSubText(`走行回数: ${params.activityCount} 回`));
  root.appendChild(createActionButton('定番ルート詳細を見る ➔', '#059669', params.onDetailClick));
  return root;
}

export function createPlacePopup(params: {
  name: string;
  categoryName?: string | null;
  visitCount: number;
  address?: string | null;
  onDetailClick: () => void;
}): HTMLElement {
  const root = createContainer(172);
  root.appendChild(createBadge(params.categoryName || 'スポット', '#b45309'));
  root.appendChild(createTitle(params.name));
  root.appendChild(createSubText(`訪問: ${params.visitCount} 回`));
  if (params.address) {
    const addr = createSubText(params.address, '#64748b', '10px');
    addr.style.marginTop = '2px';
    root.appendChild(addr);
  }
  root.appendChild(createActionButton('スポット詳細を開く ➔', '#d97706', params.onDetailClick));
  return root;
}
