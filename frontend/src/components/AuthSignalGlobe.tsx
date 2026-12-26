import { useEffect, useRef } from "react";

/**
 * Decorative, illustrative scanline globe for authentication screens.
 * No requests, location data, third-party assets, or additional dependencies.
 * The approximate coastlines and sample signal routes are purely visual.
 */
type Point = readonly [number, number]; // longitude, latitude
type V3 = readonly [number, number, number];
type Projected = { x: number; y: number; z: number };

const DEG = Math.PI / 180;
const LAND: Point[][] = [
  // North America
  [[-168,66],[-157,71],[-140,70],[-128,73],[-104,77],[-82,73],[-65,60],[-76,53],[-60,48],[-65,44],[-81,44],[-77,35],[-81,25],[-97,19],[-105,23],[-117,32],[-124,42],[-130,53],[-144,59],[-160,58]],
  [[-108,24],[-97,18],[-88,20],[-87,16],[-92,15],[-88,11],[-80,8],[-78,9],[-82,16],[-93,24]],
  [[-73,78],[-52,83],[-24,76],[-18,67],[-45,60],[-58,63]],
  [[-85,82],[-67,82],[-61,76],[-78,73],[-91,75]],
  // South America
  [[-81,11],[-72,12],[-61,9],[-51,3],[-35,-6],[-39,-18],[-48,-27],[-54,-35],[-64,-42],[-69,-55],[-75,-51],[-74,-37],[-71,-25],[-80,-9]],
  // Africa
  [[-17,35],[-7,36],[10,37],[26,32],[33,31],[35,20],[43,12],[51,10],[49,1],[42,-13],[35,-24],[28,-35],[17,-32],[12,-19],[6,-5],[-5,5],[-16,15]],
  [[44,-12],[50,-15],[49,-25],[44,-26]],
  // Europe and Asia
  [[-10,36],[-10,43],[-5,49],[8,54],[12,57],[7,61],[12,69],[29,71],[40,65],[52,68],[64,73],[89,77],[111,75],[132,71],[151,72],[168,67],[179,64],[170,54],[155,51],[145,43],[137,37],[126,40],[121,32],[121,23],[113,20],[107,11],[102,5],[99,9],[97,18],[91,22],[88,22],[80,7],[75,10],[70,22],[65,25],[55,26],[51,30],[42,34],[35,38],[27,40],[23,36],[16,40],[12,45],[4,44],[-2,43],[-6,36]],
  [[-8,50],[-4,58],[1,59],[2,52]],
  [[-10,51],[-10,55],[-6,56],[-5,52]],
  [[43,31],[57,26],[57,17],[47,13],[42,16],[37,24]],
  [[130,33],[139,42],[145,44],[143,36],[136,33]],
  [[120,18],[125,20],[126,12],[122,7],[119,13]],
  [[95,6],[105,-6],[115,-8],[120,-4],[117,2],[107,3]],
  [[120,-2],[129,-3],[134,-8],[141,-8],[151,-5],[146,-10],[132,-10]],
  // Oceania
  [[113,-22],[115,-33],[128,-35],[137,-34],[147,-39],[154,-28],[153,-16],[142,-10],[136,-14],[128,-14],[120,-19]],
  [[166,-34],[174,-37],[178,-42],[171,-46],[166,-44],[174,-38]],
];

function onLand(lon: number, lat: number) {
  return LAND.some(poly => {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if ((yi > lat) !== (yj > lat) &&
          lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  });
}

function sphere(lon: number, lat: number): V3 {
  const a = lon * DEG, b = lat * DEG, c = Math.cos(b);
  return [c * Math.sin(a), Math.sin(b), c * Math.cos(a)];
}

function normalize(v: V3): V3 {
  const len = Math.hypot(...v) || 1;
  return [v[0] / len, v[1] / len, v[2] / len];
}

// Continuous geographic scanlines instead of point-cloud dots.
const LAND_LINES: { points: V3[]; lat: number }[] = [];
for (let lat = -82; lat <= 82; lat += 2) {
  let run: V3[] = [];
  for (let lon = -180; lon <= 180; lon += 1.25) {
    if (onLand(lon, lat)) run.push(sphere(lon, lat));
    else if (run.length) {
      if (run.length > 1) LAND_LINES.push({points: run, lat});
      run = [];
    }
  }
  if (run.length > 1) LAND_LINES.push({points: run, lat});
}
const GRID_LINES: V3[][] = [];
for (let lat = -75; lat <= 75; lat += 15) {
  const line: V3[] = [];
  for(let lon=-180;lon<=180;lon+=3) line.push(sphere(lon,lat));
  GRID_LINES.push(line);
}
for(let lon=-180;lon<180;lon+=20) {
  const line: V3[] = [];
  for(let lat=-90;lat<=90;lat+=3) line.push(sphere(lon,lat));
  GRID_LINES.push(line);
}

// Illustrative closed signal tours. Each tour visits multiple regions,
// returns to its original hub and then takes a different tour.
const TOUR_SPECS: { stops: Point[]; phase: number; lime: boolean; rate: number }[] = [
  {stops:[[-0.1,51],[-74,40],[-118,34],[-99,19],[-0.1,51],[24,60],[77,29],[31,30]],phase:0.05,lime:false,rate:.63},
  {stops:[[77,29],[103,1],[139,36],[127,37],[77,29],[55,25],[13,52],[37,56]],phase:1.42,lime:true,rate:.68},
  {stops:[[-74,40],[-46,-23],[-58,-34],[-3,40],[-74,40],[-122,48],[-79,43],[-80,25]],phase:2.2,lime:false,rate:.57},
  {stops:[[139,36],[151,-33],[121,14],[103,1],[139,36],[116,40],[126,37],[138,-19]],phase:2.95,lime:false,rate:.61},
  {stops:[[13,52],[44,41],[69,42],[24,59],[13,52],[4,52],[-3,40],[31,30]],phase:.54,lime:true,rate:.66},
  {stops:[[18,-34],[36,-1],[55,25],[72,19],[18,-34],[-46,-23],[-17,15],[3,6]],phase:1.68,lime:false,rate:.60},
];

function arcBetween(from: Point, to: Point): V3[] {
  const a = sphere(...from), b = sphere(...to);
  const angle = Math.acos(Math.max(-1, Math.min(1, a[0]*b[0]+a[1]*b[1]+a[2]*b[2])));
  const sinAngle = Math.sin(angle);
  const points: V3[] = [];
  for (let i = 0; i <= 64; i++) {
    const t=i/64;
    const u = Math.sin((1-t)*angle)/sinAngle, v = Math.sin(t*angle)/sinAngle;
    const p = normalize([a[0]*u+b[0]*v,a[1]*u+b[1]*v,a[2]*u+b[2]*v]);
    const altitude=1+(.14+.15*Math.min(1,angle))*Math.sin(Math.PI*t);
    points.push([p[0]*altitude,p[1]*altitude,p[2]*altitude]);
  }
  return points;
}
const TOURS = TOUR_SPECS.map(tour => ({
  ...tour,
  legs: tour.stops.map((point, i)=>arcBetween(point,tour.stops[(i+1)%tour.stops.length])),
}));

export default function AuthSignalGlobe() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0, height = 0, dpr = 1, frame = 0, running = true;
    let last = 0, elapsed = 0, targetX = 0, targetY = 0, mouseX = 0, mouseY = 0;

    function resize() {
      if (!canvas || !ctx) return;
      const rect = canvas.getBoundingClientRect();
      width = rect.width; height = rect.height;
      dpr = Math.min(window.devicePixelRatio || 1, 1.6);
      canvas.width = Math.max(1, Math.round(width*dpr));
      canvas.height = Math.max(1, Math.round(height*dpr));
      ctx.setTransform(dpr,0,0,dpr,0,0);
    }

    function draw(t: number) {
      if (!ctx || width < 2 || height < 2) return;
      ctx.clearRect(0,0,width,height);
      const r = Math.min(width * (width < 600 ? 0.92 : 0.70), height * 1.18);
      const cx = width/2 + mouseX*9;
      const cy = height + r*0.31 + mouseY*5;
      const theta = 0.46 + t*0.075 + mouseX*0.12;
      const tilt = 0.35 + mouseY*0.10;
      const ct = Math.cos(theta), st = Math.sin(theta);
      const ca = Math.cos(tilt), sa = Math.sin(tilt);
      const project = (v: V3): Projected => {
        const x = v[0]*ct-v[2]*st;
        const z = v[0]*st+v[2]*ct;
        const y = v[1]*ca-z*sa;
        const depth = v[1]*sa+z*ca;
        return {x: cx+r*x, y:cy-r*y, z:depth};
      };

      const halo = ctx.createRadialGradient(cx,cy-r*0.35,r*0.22,cx,cy,r*1.18);
      halo.addColorStop(0,"rgba(8,49,80,0.22)");
      halo.addColorStop(.66,"rgba(14,95,150,0.28)");
      halo.addColorStop(.84,"rgba(18,170,222,0.16)");
      halo.addColorStop(1,"rgba(0,0,0,0)");
      ctx.fillStyle = halo; ctx.fillRect(0,0,width,height);

      const ocean = ctx.createRadialGradient(cx-r*.2,cy-r*.5,0,cx,cy,r);
      ocean.addColorStop(0,"rgba(10,42,75,.98)");
      ocean.addColorStop(.78,"rgba(5,23,46,.96)");
      ocean.addColorStop(1,"rgba(3,12,28,.94)");
      ctx.beginPath(); ctx.arc(cx,cy,r,0,Math.PI*2);
      ctx.fillStyle=ocean; ctx.fill();
      ctx.shadowColor="#179cf4";ctx.shadowBlur=15;ctx.strokeStyle="rgba(49,193,255,.66)";ctx.lineWidth=1.8;ctx.stroke();ctx.shadowBlur=0;

      // Fine globe grid under the illuminated continental scanlines.
      const traceSurface = (points: V3[]) => {
        ctx.beginPath();
        let drawing = false;
        for (const v of points) {
          const p = project(v);
          if (p.z <= 0.015) { drawing = false; continue; }
          if (drawing) ctx.lineTo(p.x,p.y);
          else { ctx.moveTo(p.x,p.y); drawing = true; }
        }
        ctx.stroke();
      };
      ctx.lineWidth = .7;
      ctx.strokeStyle = "rgba(52,147,196,.19)";
      for (const line of GRID_LINES) traceSurface(line);
      // A subtle electric-blue-to-aqua gradient gives each landmass depth.
      const geography = ctx.createLinearGradient(cx-r,cy,cx+r,cy-r*.5);
      geography.addColorStop(0,"rgba(36,116,255,.28)");
      geography.addColorStop(.25,"rgba(60,169,255,.91)");
      geography.addColorStop(.57,"rgba(119,231,255,.96)");
      geography.addColorStop(.85,"rgba(49,237,216,.86)");
      geography.addColorStop(1,"rgba(44,175,181,.27)");
      ctx.strokeStyle=geography;
      ctx.lineWidth=Math.max(.85,Math.min(2.25,r*.0034));
      ctx.lineCap="round";
      for (const line of LAND_LINES) traceSurface(line.points);
      ctx.lineCap="butt";

      for (const route of TOURS) {
        const step=t*route.rate+route.phase;
        const leg=Math.floor(step)%route.legs.length;
        const progress=step-Math.floor(step);
        const projected = route.legs[leg].map(project);
        // Horizon occlusion for raised arcs: hide only segments behind the sphere.
        const visible = (p: Projected) => p.z >= 0 || Math.hypot(p.x-cx,p.y-cy)>r+1;
        const color = route.lime ? "196,255,113" : "104,235,255";
        ctx.beginPath();
        let drawing = false;
        for (const p of projected) {
          if (!visible(p)) {drawing=false; continue;}
          if (!drawing) {ctx.moveTo(p.x,p.y); drawing=true;} else ctx.lineTo(p.x,p.y);
        }
        ctx.strokeStyle = "rgba("+color+",.16)";
        ctx.lineWidth = 1.35; ctx.stroke();

        const head = progress * (projected.length-1);
        for (let i=1;i<projected.length;i++) {
          const tail = head-i;
          if (tail<0 || !visible(projected[i]) || !visible(projected[i-1])) continue;
          const alpha = .19 + .77*Math.max(0,1-tail/21);
          ctx.strokeStyle="rgba("+color+","+alpha+")";
          ctx.lineWidth = 2.35;
          ctx.beginPath();ctx.moveTo(projected[i-1].x,projected[i-1].y);ctx.lineTo(projected[i].x,projected[i].y);ctx.stroke();
        }
        if(progress < .23) {
          const previous=route.legs[(leg+route.legs.length-1)%route.legs.length].map(project);
          const fade=(1-progress/.23)*.37;
          ctx.beginPath();
          let trail=false;
          for (const point of previous.slice(-18)) {
            if(!visible(point)) {trail=false;continue;}
            if(trail) ctx.lineTo(point.x,point.y);
            else {ctx.moveTo(point.x,point.y);trail=true;}
          }
          ctx.strokeStyle="rgba("+color+","+fade+")";ctx.lineWidth=1.7;ctx.stroke();
        }
        const p=projected[Math.floor(head)];
        if (visible(p)) {
          ctx.shadowColor="rgb("+color+")";ctx.shadowBlur=15;
          ctx.fillStyle="rgb("+color+")";
          ctx.beginPath();ctx.arc(p.x,p.y,2.7,0,Math.PI*2);ctx.fill();
          ctx.shadowBlur=0;
        }
        for (const index of [0,projected.length-1]) {
          const p = projected[index];
          if (p.z <= .02) continue;
          const pulse = index===0 ? progress : (progress+.15)%1;
          ctx.strokeStyle="rgba("+color+","+((1-pulse)*.6)+")";
          ctx.lineWidth=1;
          ctx.beginPath();ctx.arc(p.x,p.y,3+pulse*12,0,Math.PI*2);ctx.stroke();
          ctx.fillStyle="rgb("+color+")";
          ctx.beginPath();ctx.arc(p.x,p.y,2.4,0,Math.PI*2);ctx.fill();
        }
      }
    }

    function tick(now: number) {
      if (!running) return;
      if (!last) last=now;
      const dt = Math.min(.05,(now-last)/1000);
      last=now;
      if (!motion.matches && !document.hidden) {
        elapsed+=dt;
        const ease=1-Math.exp(-dt*4);
        mouseX+=(targetX-mouseX)*ease;mouseY+=(targetY-mouseY)*ease;
        draw(elapsed);
      }
      frame=requestAnimationFrame(tick);
    }
    function pointer(e: PointerEvent) {
      if (motion.matches || e.pointerType==="touch") return;
      targetX=e.clientX/Math.max(1,window.innerWidth)*2-1;
      targetY=e.clientY/Math.max(1,window.innerHeight)*2-1;
    }
    const resetPointer=()=>{targetX=0;targetY=0;};
    const refresh=()=>{resize();draw(elapsed);};
    const observer=new ResizeObserver(refresh);
    observer.observe(canvas);
    window.addEventListener("pointermove",pointer,{passive:true});
    window.addEventListener("blur",resetPointer);
    document.addEventListener("pointerleave",resetPointer);
    const preferenceChanged=()=>{mouseX=0;mouseY=0;draw(elapsed);};
    motion.addEventListener("change",preferenceChanged);
    refresh();frame=requestAnimationFrame(tick);
    return ()=>{
      running=false;cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("pointermove",pointer);
      window.removeEventListener("blur",resetPointer);
      document.removeEventListener("pointerleave",resetPointer);
      motion.removeEventListener("change",preferenceChanged);
    };
  },[]);

  return (
    <div
      aria-hidden="true"
      style={{
        position:"fixed", inset:"auto 0 0", height:"min(78vh, 680px)",
        overflow:"hidden", pointerEvents:"none", zIndex:0,
        maskImage:"linear-gradient(to bottom, transparent 0%, black 11%, black 100%)",
        WebkitMaskImage:"linear-gradient(to bottom, transparent 0%, black 11%, black 100%)",
      }}
    >
      <canvas ref={ref} style={{display:"block",width:"100%",height:"100%"}} />
    </div>
  );
}
