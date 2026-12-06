import {icon} from './icons.js';

const palette = {
  pine: [50, 87, 73],
  moss: [100, 123, 79],
  sage: [157, 175, 128],
  clay: [181, 99, 68],
  cream: [232, 218, 170],
  paper: [242, 227, 190],
  bronze: [163, 111, 63],
  gold: [223, 176, 90],
  wood: [142, 100, 66],
  soot: [56, 50, 38],
};

function box(mesh, center, size, color) {
  const [x, y, z] = center;
  const [w, h, d] = size.map(value => value / 2);
  const vertices = [
    [x-w, y-h, z-d], [x+w, y-h, z-d], [x+w, y+h, z-d], [x-w, y+h, z-d],
    [x-w, y-h, z+d], [x+w, y-h, z+d], [x+w, y+h, z+d], [x-w, y+h, z+d],
  ];
  for (const side of [[3,2,1,0], [1,2,6,5], [2,3,7,6], [0,1,5,4], [0,4,7,3], [4,5,6,7]]) {
    mesh.push({vertices: side.map(index => vertices[index]), color});
  }
}

// A radial profile from bottom to top, followed by the inside of a vessel if open.
function turn(mesh, profile, color, {x = 0, z = 0, segments = 20} = {}) {
  const rings = profile.map(([y, radius]) => Array.from({length: segments}, (_, index) => {
    const angle = index * Math.PI * 2 / segments;
    return [x + radius * Math.cos(angle), y, z + radius * Math.sin(angle)];
  }));
  for (let ring = 0; ring < rings.length - 1; ring++) {
    const current = rings[ring], next = rings[ring + 1];
    for (let index = 0; index < segments; index++) {
      const adjacent = (index + 1) % segments;
      mesh.push({vertices: [current[index], next[index], next[adjacent], current[adjacent]], color});
    }
  }
}

function cylinder(mesh, bottom, top, r1, r2, color, position) {
  turn(mesh, [[bottom,0], [bottom,r1], [top,r2], [top,0]], color, position);
}

// The handle extends in the plane of the cup's silhouette, with a rounded cross-section.
function mugHandle(mesh, color) {
  const rings = Array.from({length: 15}, (_, step) => {
    const theta = Math.PI * (.59 - 1.18 * step / 14);
    return Array.from({length: 8}, (_, segment) => {
      const phi = segment * Math.PI / 4;
      const raised = .071 * Math.cos(phi);
      return [.52 + (.39 + raised) * Math.cos(theta), .17 + (.39 + raised) * Math.sin(theta), .071 * Math.sin(phi)];
    });
  });
  for (let index = 0; index < rings.length - 1; index++) {
    for (let side = 0; side < 8; side++) {
      const nextSide = (side + 1) % 8;
      mesh.push({vertices: [rings[index][side], rings[index][nextSide], rings[index+1][nextSide], rings[index+1][side]], color});
    }
  }
}

function cup(mesh, isTea = false) {
  turn(mesh, [[-.7,0],[-.7,.73],[-.63,.87],[-.56,.9],[-.53,.87],[-.58,.69],[-.62,0]], isTea ? palette.wood : palette.sage);
  if (isTea) {
    turn(mesh, [[-.62,0],[-.62,.34],[-.55,.36],[-.43,.37],[-.31,.51],[-.12,.64],[.15,.72],[.19,.72],[.19,.65],[-.09,.58],[-.35,.43],[-.45,0]], palette.clay);
    cylinder(mesh, -.05, -.035, .605, .61, palette.bronze);
    return;
  }
  mugHandle(mesh, palette.pine);
  turn(mesh, [[-.61,0],[-.61,.43],[-.53,.52],[-.36,.59],[.48,.657],[.61,.63],[.61,.562],[.49,.552],[-.35,.49],[-.48,0]], palette.pine);
  turn(mesh, [[.51,.637],[.58,.638],[.61,.63],[.61,.562]], palette.cream);
  cylinder(mesh, .345, .355, .545, .548, palette.soot);
}

function goblet(mesh) {
  cylinder(mesh, -.91, -.84, .57, .61, palette.bronze);
  cylinder(mesh, -.84, -.77, .61, .35, palette.gold);
  cylinder(mesh, -.79, -.27, .09, .095, palette.bronze);
  turn(mesh, [[-.29,0],[-.29,.1],[-.22,.29],[-.04,.47],[.22,.56],[.58,.6],[.66,.58],[.66,.53],[.26,.5],[.01,.4],[-.22,0]], palette.gold);
  cylinder(mesh, .25, .26, .49, .505, palette.clay);
}

function book(mesh, color = palette.pine) {
  box(mesh,[0,-.28,0],[1.64,.11,1.42], color);
  box(mesh,[.02,-.018,.015],[1.48,.4,1.32], palette.paper);
  for (const y of [-.15,-.06,.03,.12]) {
    box(mesh,[.13,y,.685],[1.2,.013,.018], palette.cream);
  }
  box(mesh,[0,.225,0],[1.64,.115,1.42], color);
  box(mesh,[-.75,-.02,0],[.17,.49,1.42], color);
  for (const z of [-.49,.46]) box(mesh,[-.75,-.015,z],[.18,.52,.045], palette.bronze);
  box(mesh,[.09,.295,.06],[.59,.016,.63], palette.bronze);
  box(mesh,[.09,.308,.06],[.54,.009,.57], palette.cream);
  box(mesh,[.09,.318,.06],[.325,.009,.028], palette.wood);
  box(mesh,[.09,.318,.16],[.23,.009,.028], palette.wood);
  box(mesh,[.43,-.235,.74],[.125,.022,.18], palette.clay);
}

function microphone(mesh) {
  cylinder(mesh, -.89, -.8, .62, .65, palette.pine);
  cylinder(mesh, -.8, -.71, .65, .48, palette.pine);
  cylinder(mesh, -.72, -.29, .09, .085, palette.bronze);
  cylinder(mesh, -.3, .07, .24, .29, palette.pine);
  turn(mesh, [[.035,0],[.035,.305],[.115,.36],[.23,.4],[.61,.4],[.79,.35],[.87,.24],[.9,0]], palette.bronze);
  for (const y of [.16,.249,.338,.427,.516,.605,.694,.776]) {
    const radius = y > .75 ? .358 : y < .23 ? .37 : .404;
    turn(mesh, [[y,radius-.008],[y+.019,radius]], palette.soot);
  }
}

function taskboard(mesh, withChart = false) {
  box(mesh,[0,-.83,.02],[1.97,.12,.78], palette.wood);
  box(mesh,[-.73,-.5,0],[.1,.6,.14], palette.pine);
  box(mesh,[.73,-.5,0],[.1,.6,.14], palette.pine);
  box(mesh,[0,.08,0],[1.85,1.25,.14], palette.wood);
  box(mesh,[0,.08,.085],[1.72,1.13,.06], palette.pine);
  for (const x of [-.52,0,.52]) {
    if (withChart) {
      box(mesh,[x,.08,.132],[.23,(x+.85)*.6,.06], x === 0 ? palette.gold : palette.cream);
    } else {
      box(mesh,[x,.18,.13],[.4,.57,.05], palette.cream);
      box(mesh,[x,.42,.17],[.15,.07,.06], x === 0 ? palette.clay : palette.gold);
      box(mesh,[x,.15,.165],[.25,.035,.02], palette.wood);
      box(mesh,[x,.02,.165],[.31,.035,.02], palette.wood);
    }
  }
}

function lantern(mesh, tower = false) {
  const base = tower ? -.21 : -.62;
  const top = tower ? .57 : .42;
  const lightRadius = tower ? .42 : .56;
  cylinder(mesh, -.96, -.86, .68, .7, palette.wood);
  cylinder(mesh, -.86, base-.04, tower ? .53 : .6, .43, tower ? palette.cream : palette.bronze);
  if (tower) cylinder(mesh, -.51, -.28, .49, .435, palette.clay);
  cylinder(mesh, base-.05, base+.05, lightRadius + .065, lightRadius + .065, palette.pine);
  cylinder(mesh, base, top, lightRadius - .1, lightRadius - .1, palette.gold);
  for (let index = 0; index < 6; index++) {
    const angle = index * Math.PI / 3;
    box(mesh,[lightRadius*Math.cos(angle),(base+top)/2,lightRadius*Math.sin(angle)],[.072,top-base,.072], palette.bronze);
  }
  cylinder(mesh, top-.035, top+.035, lightRadius+.075, lightRadius+.075, palette.pine);
  cylinder(mesh, top+.035, .88, lightRadius+.075, .09, palette.pine);
  cylinder(mesh, .875, .96, .083, .061, palette.bronze);
}

function pocketwatch(mesh) {
  cylinder(mesh, -.33, -.04, .72, .76, palette.bronze);
  cylinder(mesh, -.04, .025, .76, .72, palette.gold);
  cylinder(mesh, .023, .041, .625, .625, palette.cream);
  for (let step = 0; step < 12; step++) {
    const angle = step * Math.PI / 6;
    box(mesh,[.55*Math.cos(angle),.051,.55*Math.sin(angle)],[.065,.007,.065], palette.wood);
  }
  box(mesh,[0,.063,-.135],[.057,.012,.36], palette.pine);
  box(mesh,[-.151,.063,0],[.37,.012,.059], palette.clay);
  cylinder(mesh, .044, .078, .069, .061, palette.bronze);
  box(mesh,[0,-.14,-.82],[.23,.14,.24], palette.bronze);
}

function pottedPlant(mesh) {
  turn(mesh, [[-.92,0],[-.92,.43],[-.84,.48],[-.31,.6],[-.25,.65],[-.12,.65],[-.12,.55],[-.77,.43],[-.82,0]], palette.clay);
  cylinder(mesh, -.22, -.202, .55, .55, palette.soot);
  box(mesh,[0,.29,0],[.052,.99,.052], palette.moss);
  for (let index = 0; index < 7; index++) {
    const angle = index * 2.4, y = index * .106 + .065;
    const c = Math.cos(angle), s = Math.sin(angle);
    const vertices = [[0,y,0],[.42*c-.16*s,y+.17,.42*s+.16*c],[.62*c,y+.29,.62*s],[.43*c+.16*s,y+.17,.43*s-.16*c]];
    const center = [.37*c,y+.24,.37*s];
    vertices.forEach((point, offset) => {
      mesh.push({vertices:[point, vertices[(offset+1)%4], center], color: offset < 2 ? palette.sage : palette.moss});
    });
  }
}

function chessboard(mesh) {
  box(mesh,[0,-.67,0],[1.73,.23,1.73], palette.wood);
  const step = .26;
  for (let row = 0; row < 6; row++) {
    for (let column = 0; column < 6; column++) {
      box(mesh,[(column-2.5)*step,-.545,(row-2.5)*step],[step,.04,step], (row+column)%2 ? palette.soot : palette.cream);
    }
  }
  const pieces = [[.39,.39,palette.pine],[-.39,-.13,palette.clay],[.13,-.39,palette.pine]];
  for (const [x,z,color] of pieces) {
    turn(mesh,[[-.525,0],[-.525,.16],[-.47,.18],[-.4,.15],[-.34,.11],[-.06,.09],[-.025,.138],[.03,.1],[.115,.125],[.2,.085],[.225,0]], color,{x,z,segments:12});
  }
}

function weighingScale(mesh) {
  cylinder(mesh,-.86,-.76,.61,.59,palette.wood);
  cylinder(mesh,-.77,.62,.13,.102,palette.bronze);
  box(mesh,[0,.49,0],[1.73,.095,.095],palette.gold);
  cylinder(mesh,.54,.73,.125,.11,palette.bronze);
  for (const x of [-.68,.68]) {
    box(mesh,[x,.18,0],[.042,.58,.042],palette.wood);
    turn(mesh,[[-.27,0],[-.27,.22],[-.18,.36],[-.1,.4],[-.06,.399],[-.08,.35],[-.2,.18],[-.21,0]],palette.bronze,{x,segments:20});
  }
}

const OBJECTS = {
  coffee: ['手冲咖啡杯', cup],
  dinner: ['晚宴高脚杯', goblet],
  street: ['随身怀表', pocketwatch],
  bookstore: ['布面精装书', book],
  progress: ['磁吸任务板', taskboard],
  market: ['市集托盘秤', weighingScale],
  defense: ['答辩桌麦克风', microphone],
  fairness: ['双盘天平', weighingScale],
  family: ['家用陶茶盏', mesh => cup(mesh, true)],
  community: ['社区发言麦克风', microphone],
  overtime: ['下班提醒座钟', pocketwatch],
  garden: ['陶盆里的小苗', pottedPlant],
  interview: ['经历记录手册', mesh => book(mesh, palette.clay)],
  station: ['站台计时表', pocketwatch],
  neighbors: ['邻里会谈茶盏', mesh => cup(mesh, true)],
  speech: ['舞台铜网麦克风', microphone],
  causality: ['会议数据展示板', mesh => taskboard(mesh, true)],
  reading: ['共读布面书', book],
  teammate: ['木制棋盘', chessboard],
  resources: ['预算取舍任务板', taskboard],
  harbor: ['回声群岛灯塔', mesh => lantern(mesh, true)],
  archive: ['纸面证词卷宗', mesh => book(mesh, palette.clay)],
  'harbor-request': ['港务室的引航灯', lantern],
  storytelling: ['说书港铜灯', lantern],
};

const START_YAW = -.48;
const START_PITCH = .44;
const STEP = Math.PI / 9;

function edge(a, b, x, y) {
  return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]);
}

function drawTriangle(frame, depths, a, b, c, color) {
  const area = edge(a, b, c[0], c[1]);
  if (Math.abs(area) < .01) return;
  const {data, width, height} = frame;
  const left = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0])));
  const right = Math.min(width - 1, Math.ceil(Math.max(a[0], b[0], c[0])));
  const top = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1])));
  const bottom = Math.min(height - 1, Math.ceil(Math.max(a[1], b[1], c[1])));
  const [red, green, blue] = color;
  for (let y = top; y <= bottom; y++) {
    for (let x = left; x <= right; x++) {
      const w = edge(b, c, x + .5, y + .5) / area;
      const v = edge(c, a, x + .5, y + .5) / area;
      const u = 1 - w - v;
      if (w < 0 || v < 0 || u < 0) continue;
      const depth = w * a[2] + v * b[2] + u * c[2];
      const pixel = y * width + x;
      if (depth < depths[pixel]) continue;
      depths[pixel] = depth;
      const offset = pixel * 4;
      data[offset] = red;
      data[offset + 1] = green;
      data[offset + 2] = blue;
      data[offset + 3] = 255;
    }
  }
}

function paint(context, frame, depths, mesh, yaw, pitch) {
  const sinY = Math.sin(yaw), cosY = Math.cos(yaw), sinP = Math.sin(pitch), cosP = Math.cos(pitch);
  const scale = frame.height * .385;
  const project = ([x,y,z]) => {
    const depth = x * sinY + z * cosY;
    return [
      frame.width / 2 + (x * cosY - z * sinY) * scale,
      frame.height * .49 - (y * cosP - depth * sinP) * scale,
      y * sinP + depth * cosP,
    ];
  };
  frame.data.fill(0);
  depths.fill(-Infinity);
  for (const {vertices, color} of mesh) {
    const [first, ...remaining] = vertices.map(project);
    for (let index = 0; index < remaining.length - 1; index++) {
      const second = remaining[index], third = remaining[index + 1];
      const u = [(second[0]-first[0])/scale, (first[1]-second[1])/scale, second[2]-first[2]];
      const v = [(third[0]-first[0])/scale, (first[1]-third[1])/scale, third[2]-first[2]];
      const normal = [u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      const length = Math.hypot(...normal);
      if (!length) continue;
      const brightness = .86 + .24 * Math.abs((normal[0]*-.35 + normal[1]*.68 + normal[2]*.55) / length);
      drawTriangle(frame, depths, first, second, third, color.map(channel => channel * brightness));
    }
  }
  context.putImageData(frame, 0, 0);
}

let viewerSequence = 0;

export function mountObjectViewer(container, scene) {
  const object = Object.hasOwn(OBJECTS, scene?.id) ? OBJECTS[scene.id] : OBJECTS.bookstore;
  const [name, build] = object;
  const id = `object-instructions-${++viewerSequence}`;
  const details = document.createElement('details');
  details.className = 'scene-object-viewer';
  details.innerHTML = `<summary><span class="scene-object-emblem">${icon('layers',17)}</span>
    <span class="scene-object-title"><small>场景物件</small><strong>${name}</strong></span>
    <span class="scene-object-disclosure">${icon('chevron-down',17)}</span></summary>
    <div class="scene-object-content">
      <div class="scene-object-stage"><canvas width="560" height="276" tabindex="0" role="img" aria-label="${name}的三维模型" aria-describedby="${id}"></canvas></div>
      <div class="scene-object-controls" role="group" aria-label="模型角度">
        <button type="button" data-turn="-1" aria-label="向左旋转" title="向左旋转">${icon('chevron-left',16)}</button>
        <button type="button" data-reset aria-label="恢复初始角度" title="恢复初始角度">${icon('refresh',15)}</button>
        <button type="button" data-turn="1" aria-label="向右旋转" title="向右旋转">${icon('chevron-right',16)}</button>
      </div>
      <p id="${id}">拖动模型，或聚焦后按方向键转动。</p>
    </div>`;
  container.append(details);

  const canvas = details.querySelector('canvas');
  const controller = new AbortController();
  const {signal} = controller;
  let yaw = START_YAW;
  let pitch = START_PITCH;
  let context, frame, depths, mesh, drag, redrawFrame = 0;
  function redraw() {
    if (context && details.open) paint(context, frame, depths, mesh, yaw, pitch);
  }
  function rotate(horizontal, vertical = 0, defer = false) {
    yaw = (yaw + horizontal) % (Math.PI * 2);
    pitch = Math.max(-.75, Math.min(1.05, pitch + vertical));
    if (!defer) redraw();
    else if (!redrawFrame) {
      redrawFrame = requestAnimationFrame(() => {
        redrawFrame = 0;
        redraw();
      });
    }
  }
  function stopDrag(event) {
    if (!drag || (event && event.pointerId !== drag.id)) return;
    if (canvas.hasPointerCapture(drag.id)) canvas.releasePointerCapture(drag.id);
    drag = undefined;
    canvas.classList.remove('is-dragging');
    if (redrawFrame) {
      cancelAnimationFrame(redrawFrame);
      redrawFrame = 0;
      if (event?.type === 'pointerup') redraw();
    }
  }
  details.addEventListener('toggle', () => {
    if (!details.open) {
      stopDrag();
      return;
    }
    if (!mesh) {
      mesh = [];
      context = canvas.getContext('2d');
      if (!context) {
        canvas.hidden = true;
        details.querySelector('.scene-object-controls').hidden = true;
        details.querySelector('p').textContent = '当前浏览器无法显示三维模型。';
        return;
      }
      frame = context.createImageData(canvas.width, canvas.height);
      depths = new Float32Array(canvas.width * canvas.height);
      build(mesh);
    }
    redraw();
  }, {signal});
  canvas.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    drag = {id:event.pointerId,x:event.clientX,y:event.clientY};
    canvas.setPointerCapture(event.pointerId);
    canvas.classList.add('is-dragging');
  }, {signal});
  canvas.addEventListener('pointermove', event => {
    if (drag?.id !== event.pointerId) return;
    rotate((event.clientX-drag.x)*.017,(event.clientY-drag.y)*.014, true);
    drag.x = event.clientX;
    drag.y = event.clientY;
  }, {signal});
  for (const type of ['pointerup','pointercancel','lostpointercapture']) {
    canvas.addEventListener(type, stopDrag, {signal});
  }
  canvas.addEventListener('keydown', event => {
    const delta = {ArrowLeft:[-STEP,0],ArrowRight:[STEP,0],ArrowUp:[0,-STEP],ArrowDown:[0,STEP]}[event.key];
    if (delta) {
      event.preventDefault();
      rotate(...delta);
    }
  }, {signal});
  for (const button of details.querySelectorAll('[data-turn]')) {
    button.addEventListener('click', () => rotate(Number(button.dataset.turn)*STEP), {signal});
  }
  details.querySelector('[data-reset]').addEventListener('click', () => {
    yaw = START_YAW;
    pitch = START_PITCH;
    redraw();
  }, {signal});
  return () => {
    controller.abort();
    stopDrag();
    details.remove();
  };
}
