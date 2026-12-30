'use client';
import {BarChart,Bar,XAxis,YAxis,Tooltip,ResponsiveContainer,CartesianGrid} from 'recharts';
import {fmt,Run,Statistic,metricLabel} from './api';

type Pair={case:{id:string;input:string;reference_answer?:string};baseline:{response?:{content:string}};candidate:{response?:{content:string}};delta:Record<string,number|null>};
type Comparison={compatible:boolean;reason?:string;baseline:Run;candidate:Run;metrics:string[];pairs:Pair[];paired:Record<string,Statistic>};
export function ComparisonEvidence({value}:{value:unknown}){
 const c=value as Comparison;
 if(!c.compatible)return <p className="error">{c.reason||'Incompatible experiments'}</p>;
 const chart=c.metrics.filter(m=>!['latency_ms','tokens','cost'].includes(m)).map(m=>({metric:metricLabel(c.baseline,m),baseline:c.baseline.metrics[m].mean,candidate:c.candidate.metrics[m].mean}));
 const distributionMetric=c.metrics.find(m=>m==='token_f1')||c.metrics.find(m=>m==='exact_match');
 const distribution=distributionMetric?Array.from({length:5},(_,i)=>{const lower=i/5,upper=(i+1)/5;const count=(values:number[])=>values.filter(v=>v>=lower&&(i===4?v<=upper:v<upper)).length;return {range:lower.toFixed(1)+'–'+upper.toFixed(1),baseline:count(c.baseline.metrics[distributionMetric].distribution),candidate:count(c.candidate.metrics[distributionMetric].distribution)}}):[];
 const worst=[...c.pairs].sort((a,b)=>(a.delta.exact_match??0)-(b.delta.exact_match??0));
 const baseline=c.baseline.metrics.exact_match?.mean;
 const candidate=c.candidate.metrics.exact_match?.mean;
 return <>
 {baseline!=null && candidate!=null && <div className="scoreDiff">
   <div>Baseline<strong>{fmt(baseline*100,1)}%</strong></div>
   <div>Candidate<strong>{fmt(candidate*100,1)}%</strong></div>
   <div>Exact match<strong>{candidate>baseline?'+':''}{fmt((candidate-baseline)*100,1)} pts</strong></div>
 </div>}
 <div className="stats"><div className="stat"><span>Baseline cases</span><strong>{c.baseline.progress.success}/{c.baseline.total}</strong></div><div className="stat"><span>Candidate cases</span><strong>{c.candidate.progress.success}/{c.candidate.total}</strong></div><div className="stat"><span>Baseline cost</span><strong>{fmt(c.baseline.metrics.cost?.sum,4)}</strong></div><div className="stat"><span>Candidate cost</span><strong>{fmt(c.candidate.metrics.cost?.sum,4)}</strong></div></div>
 {chart.length>0&&<p className="chartKey">Baseline <span>Candidate</span></p>}
 {chart.length>0&&<ResponsiveContainer width="100%" height={260}><BarChart data={chart}><CartesianGrid vertical={false} strokeDasharray="3 5"/><XAxis dataKey="metric" tick={{fontSize:10}}/><YAxis domain={[0,1]}/><Tooltip/><Bar isAnimationActive={false} dataKey="baseline" fill="#7392b3" maxBarSize={32}/><Bar isAnimationActive={false} dataKey="candidate" fill="#287d72" maxBarSize={32}/></BarChart></ResponsiveContainer>}
 {distribution.length>0&&<><h3>{distributionMetric?.replaceAll('_',' ')} score distribution</h3><ResponsiveContainer width="100%" height={200}><BarChart data={distribution}><XAxis dataKey="range"/><YAxis allowDecimals={false}/><Tooltip/><Bar isAnimationActive={false} dataKey="baseline" fill="#789ba7"/><Bar isAnimationActive={false} dataKey="candidate" fill="#287d72"/></BarChart></ResponsiveContainer></>}
 <div className="table-wrap"><table><thead><tr><th>Metric</th><th>Baseline mean</th><th>Candidate mean</th><th>Paired change</th><th>Paired samples</th></tr></thead><tbody>{c.metrics.map(m=><tr key={m}><td>{metricLabel(c.baseline,m)}</td><td>{fmt(c.baseline.metrics[m].mean,3)}</td><td>{fmt(c.candidate.metrics[m].mean,3)}</td><td>{fmt(c.paired?.[m]?.mean,3)}</td><td>{c.paired?.[m]?.count??'—'}</td></tr>)}</tbody></table></div>
 <h3>Case changes · largest drops first</h3>
 <div className="case-map" aria-hidden="true">
   {worst.slice(0,100).map(p=><i key={p.case.id} data-delta={p.delta.exact_match} />)}
 </div>{worst.slice(0,100).map(p=><details data-delta={p.delta.exact_match} key={p.case.id}><summary>{p.case.input} <span className="pill">Δ {fmt(p.delta.exact_match,2)}</span></summary><p>Reference: {p.case.reference_answer||'Unavailable'}</p><div className="formgrid"><div><h3>Baseline</h3><p>{p.baseline.response?.content||'No response'}</p></div><div><h3>Candidate</h3><p>{p.candidate.response?.content||'No response'}</p></div></div></details>)}</>;
}
type Span={id:string;span_id:string;parent_id:string|null;data:{name:string;duration_ms:number;started_at?:string;ended_at?:string;kind:string;tokens:number;error?:string;arguments?:unknown}};
type Trace={kind:string;data:Record<string,unknown>;spans:Span[];tokens:number;errors:number};
export function TraceEvidence({value}:{value:unknown}){
 const t=value as Trace;
 const spans=t.spans||[];
 const times=spans.map(s=>Date.parse(s.data.started_at||'')).filter(Number.isFinite);
 const origin=times.length?Math.min(...times):0;
 const offset=(s:Span)=>Math.max(0,(Date.parse(s.data.started_at||'')||origin)-origin);
 const total=Math.max(1,...spans.map(s=>offset(s)+s.data.duration_ms));
 function tree(parent:string|null,depth=0):React.ReactNode{return spans.filter(s=>s.parent_id===parent).map(s=><div key={s.id} style={{paddingLeft:depth*16}}><details><summary>{s.data.name} · {s.data.kind} · {s.data.duration_ms} ms</summary><div className="progress"><i style={{marginLeft:(offset(s)/total*100)+'%',width:(s.data.duration_ms/total*100)+'%'}}/></div><pre tabIndex={0}>{JSON.stringify(s.data,null,2)}</pre></details>{tree(s.span_id,depth+1)}</div>)}
 return <><div className="stats"><div className="stat"><span>Spans</span><strong>{spans.length}</strong></div><div className="stat"><span>Tokens</span><strong>{t.tokens}</strong></div><div className="stat"><span>Errors</span><strong>{t.errors}</strong></div></div>{tree(null)}<h3>Trace evidence</h3><pre tabIndex={0}>{JSON.stringify(t.data,null,2)}</pre></>;
}
