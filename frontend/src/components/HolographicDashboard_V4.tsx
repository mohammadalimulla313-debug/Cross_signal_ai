import { useId, useState, useEffect, useRef, type CSSProperties } from "react";
import "./HolographicDashboard_V4.css";
import overviewVisual from "./CrossSignalOverviewVisual.mp4";

/** Presentation-only interface. Map actual existing API state into these props.
 * No demo data, backend calls, authentication logic, or automatic correlation here.
 * null/undefined means unavailable; zero is a real value. */
export type DashboardCount = { label: string; value: number };
export type DashboardTrend = { label: string; value: number };
export type DashboardReport = {
  id: string; channel: string; category?: string; status?: string; source?: string;
};
export interface HolographicDashboardProps {
  metrics: {
    reports?: number | null;
    suspicious?: number | null;
    indicators?: number | null;
    confirmed?: number | null;
    candidates?: number | null;
    clusters?: number | null;
  };
  channels?: DashboardCount[] | null;
  trend?: DashboardTrend[] | null;
  indicators?: DashboardCount[] | null;
  reports?: DashboardReport[] | null;
  channelOptions?: { label: string; value: string }[];
  activeChannel?: string;
  onChannelChange?: (value: string) => void;
  onRefresh?: () => void;
  onRunCorrelation?: () => void;
  onOpenReport?: (id: string) => void;
  onViewReports?: () => void;
  loading?: boolean;
  correlating?: boolean;
  error?: string | null;
  updatedLabel?: string;
}
const COLORS = ["#62d9f5", "#368dff", "#c2f477", "#67e3ce", "#efbc78", "#aaa4ff"];
const fmt = (n?: number | null) => typeof n === "number" && Number.isFinite(n) ? n.toLocaleString() : "—";
const usable = (values?: DashboardCount[] | null) => (values || []).filter(v => typeof v.label === "string" && Number.isFinite(v.value) && v.value >= 0);
const empty = (message: string) => <div className="cs-holo-empty">{message}</div>;
const colorStyle = (color: string, name = "--accent"): CSSProperties => ({ [name]: color } as CSSProperties);

// Original procedural decoration: circuit traces and travelling light pulses.
// These lights are visual only and never represent observed threat events.
function installCircuitCanvas(canvas: HTMLCanvasElement): () => void {
  const context=canvas.getContext("2d");
  if(!context) return ()=>{};
  const ctx=context;
  const motion=window.matchMedia("(prefers-reduced-motion: reduce)");
  type P={x:number;y:number};
  type Trace={points:P[]; lengths:number[]; total:number; phase:number; speed:number; amber:boolean};
  let width=1,height=1,dpr=1,traces:Trace[]=[],pads:{x:number;y:number;size:number}[]=[],frame=0,clock=0,last=0,alive=true;
  function makeScene(){
    const rect=canvas.getBoundingClientRect();
    width=Math.max(1,rect.width);height=Math.max(1,rect.height);
    // Bound backing resolution for tall workspaces and high-DPI screens.
    dpr=Math.min(window.devicePixelRatio||1,1.6,4096/Math.max(width,height));
    canvas.width=Math.max(1,Math.round(width*dpr));canvas.height=Math.max(1,Math.round(height*dpr));
    ctx.setTransform(dpr,0,0,dpr,0,0);
    let seed=438217;
    const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
    const grid=Math.max(22,Math.min(48,width/30));
    const columns=Math.ceil(width/grid)+12, rows=Math.ceil(height/grid)+12;
    const ox=-6*grid,oy=-6*grid;
    traces=[];pads=[];
    const count=Math.max(28,Math.min(100,Math.round(width*height/26000)));
    for(let i=0;i<count;i++){
      const x=ox+Math.floor(rand()*columns)*grid,y=oy+Math.floor(rand()*rows)*grid;
      const dir=rand()<.5?1:-1,dy=rand()<.5?1:-1;
      const a=(2+Math.floor(rand()*7))*grid,b=(1+Math.floor(rand()*4))*grid,c=(1+Math.floor(rand()*4))*grid;
      const turn=Math.min(grid,b,c);
      const points=[{x,y},{x:x+dir*a,y},{x:x+dir*(a+turn),y:y+dy*turn},{x:x+dir*(a+turn),y:y+dy*(b+turn)},{x:x+dir*(a+2*turn),y:y+dy*(b+2*turn)},{x:x+dir*(a+2*turn+c),y:y+dy*(b+2*turn)}];
      const lengths=[0];
      for(let j=1;j<points.length;j++)lengths.push(lengths[j-1]+Math.hypot(points[j].x-points[j-1].x,points[j].y-points[j-1].y));
      traces.push({points,lengths,total:lengths[lengths.length-1],phase:rand(),speed:.08+rand()*.13,amber:rand()<.25});
    }
    for(let i=0;i<Math.min(27,Math.ceil(count*.65));i++)pads.push({x:ox+Math.floor(rand()*columns)*grid,y:oy+Math.floor(rand()*rows)*grid,size:grid*(.28+rand()*.42)});
  }
  function sample(trace:Trace,distance:number):P {
    const d=Math.max(0,Math.min(trace.total,distance));
    let j=1;
    while(j<trace.lengths.length-1&&trace.lengths[j]<d)j++;
    const a=trace.points[j-1],b=trace.points[j],f=(d-trace.lengths[j-1])/Math.max(1,trace.lengths[j]-trace.lengths[j-1]);
    return {x:a.x+(b.x-a.x)*f,y:a.y+(b.y-a.y)*f};
  }
  function draw(time:number){
    ctx.clearRect(0,0,width,height);ctx.save();
    // The slight diagonal tilt evokes the reference's three-dimensional board.
    ctx.translate(width/2,height/2);ctx.rotate(-.16);ctx.translate(-width/2,-height/2);
    ctx.lineJoin="round";ctx.lineCap="round";
    for(const trace of traces){
      const color=trace.amber?"255,170,86":"71,210,246";
      ctx.beginPath();
      trace.points.forEach((p,i)=>{if(i===0)ctx.moveTo(p.x,p.y);else ctx.lineTo(p.x,p.y)});
      ctx.strokeStyle="rgba("+color+","+(trace.amber?.17:.29)+")";ctx.lineWidth=1.1;ctx.stroke();
      const start=trace.points[0],end=trace.points[trace.points.length-1];
      ctx.fillStyle="rgba("+color+",.37)";
      ctx.fillRect(start.x-2,start.y-2,4,4);ctx.fillRect(end.x-2,end.y-2,4,4);
      const head=((time*trace.speed+trace.phase)%1)*trace.total;
      const tailLength=Math.min(98,trace.total*.24);
      for(let i=0;i<10;i++){
        const a=head-tailLength*(10-i)/10,b=head-tailLength*(9-i)/10;
        if(b<0)continue;
        const p=sample(trace,a),q=sample(trace,b);
        ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);
        ctx.strokeStyle="rgba("+color+","+(.10+.58*i/9)+")";
        ctx.lineWidth=1.7;ctx.stroke();
      }
      const p=sample(trace,head);
      ctx.shadowBlur=11;ctx.shadowColor="rgb("+color+")";ctx.fillStyle="rgba("+color+",.95)";
      ctx.fillRect(p.x-1.7,p.y-1.7,3.4,3.4);ctx.shadowBlur=0;
    }
    for(const p of pads){
      ctx.strokeStyle="rgba(73,203,235,.26)";ctx.lineWidth=.9;ctx.strokeRect(p.x,p.y,p.size,p.size);
      const side=p.size*.17;
      for(let i=0;i<4;i++){
        const x=p.x+p.size*(.12+.23*i),y=p.y+p.size*(.12+.23*i);
        ctx.fillStyle="rgba(86,216,245,.26)";
        ctx.fillRect(x,p.y-side,1.5,side);ctx.fillRect(x,p.y+p.size,1.5,side);
        ctx.fillRect(p.x-side,y,side,1.5);ctx.fillRect(p.x+p.size,y,side,1.5);
      }
    }
    ctx.restore();
  }
  const refresh=()=>{makeScene();draw(clock)};
  const observer=new ResizeObserver(refresh);observer.observe(canvas);
  const animate=(now:number)=>{
    if(!alive)return;
    if(!last)last=now;
    const dt=Math.min(.05,(now-last)/1000);last=now;
    if(!motion.matches&&!document.hidden){clock+=dt;draw(clock);}
    frame=requestAnimationFrame(animate);
  };
  const onMotion=()=>draw(clock);
  motion.addEventListener("change",onMotion);
  refresh();frame=requestAnimationFrame(animate);
  return ()=>{alive=false;cancelAnimationFrame(frame);observer.disconnect();motion.removeEventListener("change",onMotion);};
}


function CircuitBackground() {
  const ref=useRef<HTMLCanvasElement>(null);
  useEffect(()=>{if(ref.current)return installCircuitCanvas(ref.current);},[]);
  return <canvas className="cs-holo-circuit" ref={ref} aria-hidden="true"/>;
}


function OverviewVisual() {
  const ref=useRef<HTMLVideoElement>(null);
  const [reduceMotion,setReduceMotion]=useState(()=>typeof window!=="undefined"&&window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(()=>{
    const query=window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync=()=>setReduceMotion(query.matches);
    query.addEventListener("change",sync);
    return ()=>query.removeEventListener("change",sync);
  },[]);
  useEffect(()=>{
    const video=ref.current;
    if(!video)return;
    if(reduceMotion)video.pause();
    else {video.muted=true;void video.play().catch(()=>{});}
  },[reduceMotion]);
  return <figure className="cs-holo-visual">
    <video ref={ref} className="cs-holo-visual-video" src={overviewVisual}
      muted loop playsInline autoPlay={!reduceMotion} controls={reduceMotion} preload="metadata"
      aria-label="Decorative holographic chart animation, not live system data"/>
    <figcaption><span>HOLOGRAPHIC VISUAL</span><span>Illustration · not live data</span></figcaption>
  </figure>;
}

function Glyph({ index }: { index: number }) {
  const paths = [
    "M7 3h7l4 4v14H6V3h1M14 3v5h5M9 12h6M9 16h6",
    "M5 5h5v5H5zM14 14h5v5h-5zM10 8l4 6M14 5h5v5h-5zM8 10v4",
    "M9 14l6-6M7 17l-2 2a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0M17 7l2-2a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0",
    "M12 3l9 5-9 5-9-5 9-5M3 12l9 5 9-5M3 16l9 5 9-5"
  ];
  return <svg viewBox={index===2?"-2 0 28 24":"0 0 24 24"} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[index]}/></svg>;
}

function Donut({ values }: { values?: DashboardCount[] | null }) {
  const [active, setActive] = useState<number | null>(null);
  const data=usable(values).filter(v=>v.value>0);
  const total=data.reduce((s,v)=>s+v.value,0);
  if(!total) return empty(values == null ? "Channel distribution unavailable." : "No reports in the selected channels.");
  const radius=70, strokeWidth=29, circumference=2*Math.PI*radius;
  let offset=0;
  const segments=data.map((entry,index)=>{
    const length=entry.value/total*circumference;
    const segment={...entry,index,length,offset,color:COLORS[index%COLORS.length]};
    offset+=length;
    return segment;
  });
  const selected=active!==null ? segments[active] : undefined;
  return <div className="cs-holo-donut-wrap">
    <svg viewBox="0 0 200 200" className="cs-holo-donut" role="img" aria-label="Report distribution by source channel">
      <g transform="rotate(-90 100 100)">
        <circle className="cs-holo-track" cx="100" cy="100" r={radius} fill="none" strokeWidth={strokeWidth} />
        {segments.map(s=>{
          const isActive=active===s.index;
          const gap=Math.min(5,s.length*.22);
          const visibleLength=Math.max(0,s.length-gap);
          return <circle key={s.label} className={"cs-holo-segment"+(isActive?" is-active":"")} cx="100" cy="100" r={radius}
            fill="none" stroke={s.color} strokeWidth={strokeWidth}
            strokeDasharray={`${visibleLength} ${circumference-visibleLength}`}
            strokeDashoffset={-s.offset}
            opacity={active===null||isActive?1:.42} style={colorStyle(s.color,"--seg-color")}
            onMouseEnter={()=>setActive(s.index)} onMouseLeave={()=>setActive(null)}
            onClick={()=>setActive(isActive?null:s.index)}><title>{s.label}: {fmt(s.value)} ({Math.round(s.value/total*100)}%)</title></circle>;
        })}
      </g>
      <text x="100" y="93" textAnchor="middle" fill="#eaf4fc" fontSize="29" fontWeight="680">{selected?fmt(selected.value):fmt(total)}</text>
      <text x="100" y="112" fill="#91a8b9" textAnchor="middle" fontSize="10">{selected?Math.round(selected.value/total*100)+"% of reports":"TOTAL REPORTS"}</text>
    </svg>
    <div className="cs-holo-legend">{segments.map(s=><button key={s.label} type="button"
      className={active===s.index?"is-active":""} onMouseEnter={()=>setActive(s.index)} onMouseLeave={()=>setActive(null)}
      onFocus={()=>setActive(s.index)} onBlur={()=>setActive(null)} onClick={()=>setActive(active===s.index?null:s.index)}>
      <i className="cs-holo-dot" style={colorStyle(s.color,"--seg-color")}/><span>{s.label}</span><strong>{fmt(s.value)}</strong>
    </button>)}</div>
  </div>;
}

function TrendChart({ values }: { values?: DashboardTrend[] | null }) {
  const id=useId().replace(/[^a-zA-Z0-9_-]/g,"");
  const [hover,setHover]=useState<number | null>(null);
  const data=usable(values);
  if(data.length<2) return empty(values == null?"Dated report data is unavailable.":"Not enough report dates to display a trend.");
  // Use chronological, consistently bucketed data supplied by the caller.
  const max=Math.max(1,...data.map(v=>v.value));
  const ceiling=Math.max(4,Math.ceil(max/4)*4);
  const W=600,H=218,left=47,right=18,top=17,bottom=36;
  const plotW=W-left-right,plotH=H-top-bottom;
  const points=data.map((v,i)=>({ ...v,x:left+plotW*i/(data.length-1),y:top+plotH*(1-v.value/ceiling) }));
  const poly=points.map(p=>p.x+","+p.y).join(" ");
  const area=left+","+(H-bottom)+" "+poly+" "+(W-right)+","+(H-bottom);
  const curr=hover===null?undefined:points[hover];
  return <svg className="cs-holo-trend-svg" viewBox={"0 0 "+W+" "+H} role="img" aria-label="Report volume trend">
    <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#62d9f5" stopOpacity=".27"/><stop offset="100%" stopColor="#368dff" stopOpacity=".015"/></linearGradient></defs>
    {[0,1,2,3,4].map(i=>{const y=top+plotH*i/4;return <g key={i}><line className="cs-holo-gridline" x1={left} y1={y} x2={W-right} y2={y}/><text className="cs-holo-chartlabel" x={left-9} y={y+4} textAnchor="end">{fmt(ceiling*(4-i)/4)}</text></g>;})}
    <polygon points={area} fill={"url(#"+id+")"}/>
    <polyline points={poly} pathLength="1" className="cs-holo-series" />
    {points.map((p,i)=><g key={p.label+"-"+i}>
      {(i===0||i===points.length-1||i%Math.ceil(points.length/6)===0)&&<text className="cs-holo-chartlabel" x={p.x} y={H-12} textAnchor="middle">{p.label}</text>}
      <circle className="cs-holo-point" cx={p.x} cy={p.y} r="13" fill="transparent" tabIndex={0}
        onFocus={()=>setHover(i)} onBlur={()=>setHover(null)} onMouseEnter={()=>setHover(i)} onMouseLeave={()=>setHover(null)}
        role="img" aria-label={p.label+": "+fmt(p.value)+" reports"}><title>{p.label}: {fmt(p.value)} reports</title></circle>
    </g>)}
    {curr&&<g pointerEvents="none"><line x1={curr.x} x2={curr.x} y1={top} y2={H-bottom} stroke="#62d9f588" strokeDasharray="3 4"/><circle cx={curr.x} cy={curr.y} r="4.5" fill="#eaf4fc" stroke="#62d9f5" strokeWidth="2"/><rect x={Math.min(W-137,Math.max(left,curr.x-58))} y={Math.max(0,curr.y-35)} rx="5" width="124" height="25" fill="#102836" stroke="#62d9f588"/><text x={Math.min(W-137,Math.max(left,curr.x-58))+62} y={Math.max(0,curr.y-35)+16} textAnchor="middle" fontSize="11" fill="#eaf4fc">{fmt(curr.value)} reports</text></g>}
  </svg>;
}

export default function HolographicDashboard(p:HolographicDashboardProps) {
  const m=p.metrics;
  const cards=[
    {title:"Reports ingested",value:m.reports,detail:m.suspicious==null?"Total source reports":fmt(m.suspicious)+" classified suspicious",color:"#62d9f5"},
    {title:"Unique indicators",value:m.indicators,detail:"Extracted entities",color:"#368dff"},
    {title:"Confirmed links",value:m.confirmed,detail:m.candidates==null?"Analyst-confirmed relationships":fmt(m.candidates)+" candidates pending review",color:"#c2f477"},
    {title:"Campaign clusters",value:m.clusters,detail:"Identified clusters",color:"#67e3ce"}
  ];
  const indicators=usable(p.indicators).slice(0,6);
  const maxIndicator=Math.max(1,...indicators.map(v=>v.value));
  return <main className="cs-holo">
    <div className="cs-holo-inner">
      <section className="cs-holo-intro" aria-label="Intelligence summary" onPointerMove={e=>{
        const r=e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--mx",(e.clientX-r.left)+"px");
        e.currentTarget.style.setProperty("--my",(e.clientY-r.top)+"px");
      }}>
      <CircuitBackground/>
      <div className="cs-holo-overview-row">
      <header className="cs-holo-heading">
        <div><span className="cs-holo-kicker">01 / CROSS-CHANNEL THREAT INTELLIGENCE</span><h1>Intelligence overview</h1><p>{p.updatedLabel||"Report activity and cross-channel correlations"}</p></div>
        <div className="cs-holo-actions">
          {p.channelOptions?.length&&p.onChannelChange&&<select aria-label="Filter report channels" value={p.activeChannel} onChange={e=>p.onChannelChange?.(e.target.value)}>{p.channelOptions.map(c=><option key={c.value} value={c.value}>{c.label}</option>)}</select>}
          {p.onRefresh&&<button type="button" onClick={p.onRefresh} disabled={p.loading}>{p.loading?"Refreshing…":"↻ Refresh"}</button>}
          {p.onRunCorrelation&&<button className="cs-holo-primary" type="button" disabled={p.correlating||p.loading} onClick={p.onRunCorrelation}>{p.correlating?"Running…":"Run correlation"}{!p.correlating&&<span className="cs-holo-button-arrow" aria-hidden="true">↗</span>}</button>}
        </div>
      </header>
      <OverviewVisual/>
      </div>
      {p.error&&<div className="cs-holo-error" role="alert">{p.error}</div>}
      {p.loading&&<p className="cs-holo-sub" role="status" style={{marginBottom:12}}>Loading dashboard data…</p>}
      <section aria-label="Headline metrics" className="cs-holo-grid cs-holo-metrics">
        {cards.map((card,i)=><article className="cs-holo-panel cs-holo-stat" style={colorStyle(card.color)} key={card.title}>
          <div className="cs-holo-stat-top"><span className="cs-holo-stat-label">{card.title}</span><span className="cs-holo-icon"><Glyph index={i}/></span></div>
          <strong className="cs-holo-value">{fmt(card.value)}</strong><p className="cs-holo-sub">{card.detail}</p>
        </article>)}
      </section>
      </section>
      <section className="cs-holo-grid cs-holo-charts" aria-label="Report analytics">
        <article className="cs-holo-panel cs-holo-chart">
          <div className="cs-holo-card-head"><div><span className="cs-holo-kicker">ACTIVITY / 01</span><h2>Report activity</h2><p className="cs-holo-sub">Reports by recorded time period</p></div><span className="cs-holo-tag">TREND</span></div>
          <TrendChart values={p.trend}/>
        </article>
        <article className="cs-holo-panel cs-holo-chart">
          <div className="cs-holo-card-head"><div><span className="cs-holo-kicker">SIGNALS / 02</span><h2>Channel distribution</h2><p className="cs-holo-sub">Breakdown by report source</p></div><span className="cs-holo-tag">CHANNELS</span></div>
          <Donut values={p.channels}/>
        </article>
      </section>
      <section className="cs-holo-grid cs-holo-bottom" aria-label="Investigation overview">
        <article className="cs-holo-panel cs-holo-table-panel">
          <div className="cs-holo-card-head"><div><span className="cs-holo-kicker">INTELLIGENCE / 03</span><h2>Recent flagged reports</h2><p className="cs-holo-sub">Latest reports requiring attention</p></div>{p.onViewReports&&<button type="button" onClick={p.onViewReports}>View reports ↗</button>}</div>
          {p.reports?.length?<div className="cs-holo-table-scroll"><table className="cs-holo-table"><thead><tr><th>Report ID</th><th>Channel</th><th>Classification</th><th>Status</th>{p.reports.some(r=>r.source)&&<th>Dataset</th>}{p.onOpenReport&&<th>Open</th>}</tr></thead><tbody>{p.reports.map(r=><tr key={r.id}><td className="cs-holo-report-id">{r.id}</td><td>{r.channel}</td><td>{r.category||"Unavailable"}</td><td><span className={"cs-holo-status"+(/suspicious/i.test(r.status||"")?" is-suspicious":/high|malicious/i.test(r.status||"")?" is-risk":"")}>{r.status||"Unavailable"}</span></td>{p.reports?.some(x=>x.source)&&<td>{r.source||"Unavailable"}</td>}{p.onOpenReport&&<td><button type="button" aria-label={"Open report "+r.id} onClick={()=>p.onOpenReport?.(r.id)}>↗</button></td>}</tr>)}</tbody></table></div>:empty(p.reports==null?"Recent report data unavailable.":"No flagged reports in this selection.")}
        </article>
        <article className="cs-holo-panel cs-holo-indicators">
          <div className="cs-holo-card-head"><div><span className="cs-holo-kicker">PATTERNS / 04</span><h2>Recurring indicators</h2><p className="cs-holo-sub">Most frequently observed entities</p></div><span className="cs-holo-tag">COUNT</span></div>
          {indicators.length?indicators.map(v=><div className="cs-holo-bar-row" key={v.label}><span title={v.label}>{v.label}</span><strong>{fmt(v.value)}×</strong><div className="cs-holo-bar" role="img" aria-label={v.label+": "+fmt(v.value)+" occurrences"}><i style={{width:100*v.value/maxIndicator+"%"}}/></div></div>):empty(p.indicators==null?"Indicator frequency unavailable.":"No recurring indicators.")}
        </article>
      </section>
      <footer className="cs-holo-footer"><span>CROSSSIGNAL AI / INTELLIGENCE CONSOLE</span><span>Candidate relationships are not confirmed links.</span></footer>
    </div>
  </main>;
}
